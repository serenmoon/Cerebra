"""配置体检：检测功能之间、功能与宿主设置之间的冲突。

为什么需要
----------
有些配置组合单独看都合法，凑在一起就会**静默失效**或**互相抵消**：

- 上下文接管开着、L1 缓冲关着 -> 两者都不提供上下文，模型什么历史都看不到
- 纯 @ 回复开着、宿主 ``empty_mention_waiting`` 也开着 -> 消息先被宿主拦掉，
  插件的接管永远收不到，功能装了等于没装
- 主动回复主开关关着、子开关却开着 -> 用户以为开了，实际不会触发
- 情绪/知识层主开关关着、子项却开着 -> 同上

这些都不是崩溃，是「看起来在工作，其实没生效」，最难排查。所以做成
可观察的体检项，而不是只写日志。

设计原则
--------
1. **只读**：体检不改任何配置，只报告。是否调整由用户决定。
2. **每条冲突带定位信息**：``key`` 指向具体配置项，前端据此把该项标灰。
3. **区分严重度**：
   - ``error``  功能实际不生效（用户以为开了）
   - ``warning`` 功能生效但结果可能与预期不符
   - ``info``   可优化，不影响正确性
4. 规则表是纯数据，便于测试与后续增删。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# 严重度
SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"


@dataclass
class Finding:
    """一条体检结论。"""

    rule_id: str
    severity: str
    title: str
    detail: str
    # 涉及的配置键（点分路径），前端据此标灰/高亮
    keys: List[str] = field(default_factory=list)
    # 建议动作
    suggestion: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "keys": list(self.keys),
            "suggestion": self.suggestion,
        }


def _get(config: Any, key: str, default: Any = None) -> Any:
    """按点分路径读配置，缺失或异常一律返回默认值。

    配置对象可能是 Config 包装器，也可能是普通 dict；两种都支持。
    """
    try:
        if hasattr(config, "get"):
            value = config.get(key, default)
            # Config.get 对未知键可能返回 None 而非 default
            return default if value is None else value
        node: Any = config
        for part in key.split("."):
            if isinstance(node, dict):
                node = node.get(part)
            else:
                return default
            if node is None:
                return default
        return node
    except Exception:
        return default


def _as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


# ----------------------------------------------------------------------
# 规则实现
# ----------------------------------------------------------------------


def _rule_context_takeover_vs_l1(config: Any) -> Optional[Finding]:
    """上下文接管 与 L1 缓冲：至少开一个，否则模型看不到任何历史。"""
    takeover = _as_bool(_get(config, "context_control.enable_conversation_cleanup"), False)
    l1 = _as_bool(_get(config, "l1_buffer.enable"), True)

    if takeover and not l1:
        return Finding(
            rule_id="context_takeover_without_l1",
            severity=SEVERITY_ERROR,
            title="上下文接管开着，但 L1 缓冲关着 —— 模型将看不到任何对话历史",
            detail=(
                "「清空内置对话历史」会清空 AstrBot 的 req.contexts，"
                "本意是让上下文完全由插件的 L1/L2/L3 提供。但 L1 缓冲同时关闭时，"
                "L2/L3 只提供检索到的长期片段，不提供最近对话，结果是模型连"
                "「刚才说了什么」都不知道。"
            ),
            keys=[
                "context_control.enable_conversation_cleanup",
                "l1_buffer.enable",
            ],
            suggestion=(
                "二选一：开启 L1 缓冲（推荐，保留最近对话），"
                "或关闭「清空内置对话历史」（改用 AstrBot 内置对话历史）。"
            ),
        )
    return None


def _rule_context_takeover_cost(config: Any) -> Optional[Finding]:
    """开启清空内置历史时，提示缓存与成本代价。

    这是插件市场审核关注的点：清空 req.contexts 会让宿主的 prompt 缓存
    每轮失效，token 成本与延迟上升。功能本身合法，但用户应当知情。
    """
    if not _as_bool(_get(config, "context_control.enable_conversation_cleanup"), False):
        return None
    return Finding(
        rule_id="context_takeover_cache_cost",
        severity=SEVERITY_INFO,
        title="已开启「清空内置对话历史」—— 上下文缓存每轮失效，成本会上升",
        detail=(
            "每次 LLM 请求前清空 req.contexts，模型看到的对话结构每轮都变，"
            "宿主的 prompt 缓存无法命中，因此每轮都要重新计算完整 prompt。"
            "表现为 token 消耗与首字延迟上升。功能本身可用，但需要知情。"
        ),
        keys=["context_control.enable_conversation_cleanup"],
        suggestion=(
            "若内置历史与插件记忆重复不明显，建议关闭此项（默认即关闭），"
            "让两套上下文并存：内置历史提供最近对话，插件记忆提供长期资料。"
        ),
    )


def _rule_pure_at_vs_host_setting(config: Any, host: Optional[Dict[str, Any]]) -> Optional[Finding]:
    """纯 @ 回复 与宿主 empty_mention_waiting：后者开着会让前者永远收不到消息。"""
    pure_at = _as_bool(_get(config, "extras.pure_at_reply.enable"), False)
    if not pure_at:
        return None

    # 宿主设置需要调用方传入；拿不到时不误报，只在明确开启时提示
    waiting: Optional[bool] = None
    if host:
        raw = host.get("empty_mention_waiting")
        if raw is not None:
            waiting = _as_bool(raw)

    if waiting is True:
        return Finding(
            rule_id="pure_at_blocked_by_host",
            severity=SEVERITY_ERROR,
            title="纯 @ 回复已开启，但宿主会先拦截这条消息 —— 功能实际不生效",
            detail=(
                "AstrBot 平台的「只 @ 机器人是否触发等待」"
                "（platform_settings.empty_mention_waiting）开着时，"
                "单独的 @ 消息会先被宿主内置处理器接走，本插件的接管收不到，"
                "因此「纯 @ 回复」装了等于没装。"
            ),
            keys=["extras.pure_at_reply.enable"],
            suggestion=(
                "到 AstrBot 平台设置中关闭 empty_mention_waiting，"
                "或关闭本插件的纯 @ 回复接管。"
            ),
        )

    if waiting is None:
        return Finding(
            rule_id="pure_at_host_setting_unknown",
            severity=SEVERITY_WARNING,
            title="纯 @ 回复已开启，但无法确认宿主是否也在接管",
            detail=(
                "本插件要求宿主的 platform_settings.empty_mention_waiting 为关闭状态，"
                "否则纯 @ 消息会先被宿主拦截。当前未能读取该设置。"
            ),
            keys=["extras.pure_at_reply.enable"],
            suggestion="手动确认 AstrBot 平台设置中「只 @ 机器人是否触发等待」已关闭。",
        )
    return None


def _rule_proactive_children(config: Any) -> List[Finding]:
    """主动回复主开关关闭时，其子开关开了也不会有任何效果。"""
    findings: List[Finding] = []
    enabled = _as_bool(_get(config, "proactive.enabled"), True)
    if enabled:
        return findings

    children = {
        "proactive.proactive_enabled": "启用主动发起话题",
        "proactive.private_enabled": "启用私聊主动消息",
        "proactive.stats_enabled": "启用决策统计",
    }
    active = [key for key in children if _as_bool(_get(config, key), False)]
    if not active:
        return findings

    names = "、".join(children[k] for k in active)
    findings.append(
        Finding(
            rule_id="proactive_master_off",
            severity=SEVERITY_ERROR,
            title=f"主动回复总开关已关闭，但「{names}」仍处于开启状态",
            detail=(
                "总开关关闭后不进行任何主动发言评估，这些子开关不会生效。"
                "子项保留原值，重新打开总开关即恢复。"
            ),
            keys=["proactive.enabled"] + active,
            suggestion="要么打开主动回复总开关，要么把用不上的子项关掉以免误判。",
        )
    )
    return findings


def _rule_master_switch_children(
    config: Any,
    master_key: str,
    master_label: str,
    children: Dict[str, str],
) -> List[Finding]:
    """通用规则：主开关关闭时，子项开着是无效配置。"""
    findings: List[Finding] = []
    if _as_bool(_get(config, master_key), True):
        return findings

    active = [key for key in children if _as_bool(_get(config, key), False)]
    if not active:
        return findings

    names = "、".join(children[k] for k in active)
    findings.append(
        Finding(
            rule_id=f"{master_key.replace('.', '_')}_off",
            severity=SEVERITY_WARNING,
            title=f"{master_label}已关闭，但「{names}」仍开启",
            detail="主开关关闭后这些子项不会生效，配置值会保留。",
            keys=[master_key] + active,
            suggestion=f"如暂不使用，可一并关闭这些子项；重新启用{master_label}后会自动恢复。",
        )
    )
    return findings


def _rule_emotion_children(config: Any) -> List[Finding]:
    return _rule_master_switch_children(
        config,
        "emotion.enable",
        "情绪中枢",
        {
            "emotion.inject": "注入情绪状态",
            "emotion.idle_check": "启用空闲发酵",
            "emotion.debug": "情绪调试日志",
        },
    )


def _rule_kb_children(config: Any) -> List[Finding]:
    return _rule_master_switch_children(
        config,
        "kb.enable",
        "知识层",
        {
            "kb.note_degraded": "降级时注明覆盖缺口",
        },
    )


def _rule_image_parsing(config: Any) -> Optional[Finding]:
    """图片解析关闭时，其 provider / 模式等子项无意义。"""
    if _as_bool(_get(config, "l1_buffer.image_parsing.enable"), False):
        return None
    provider = _get(config, "l1_buffer.image_parsing.provider", "")
    if not provider:
        return None
    return Finding(
        rule_id="image_parsing_off_with_provider",
        severity=SEVERITY_INFO,
        title="图片解析已关闭，但配置了专用 Provider",
        detail="图片解析关闭时不会调用该 Provider，配置值保留。",
        keys=["l1_buffer.image_parsing.enable", "l1_buffer.image_parsing.provider"],
        suggestion="如长期不用可清空该 Provider；重新启用图片解析后会自动生效。",
    )


def _rule_private_whitelist(config: Any) -> Optional[Finding]:
    """私聊主动消息开着但白名单为空 -> 实际上一个私聊都不会触发。"""
    if not _as_bool(_get(config, "proactive.private_enabled"), False):
        return None
    whitelist = _get(config, "proactive.private_whitelist", [])
    if isinstance(whitelist, str):
        whitelist = [x.strip() for x in whitelist.split(",") if x.strip()]
    if whitelist:
        return None
    return Finding(
        rule_id="private_enabled_empty_whitelist",
        severity=SEVERITY_WARNING,
        title="私聊主动消息已开启，但白名单为空 —— 不会对任何私聊生效",
        detail="白名单为空表示不启用任何私聊会话的主动消息。",
        keys=["proactive.private_enabled", "proactive.private_whitelist"],
        suggestion="填写允许主动消息的用户 ID，或关闭「启用私聊主动消息」。",
    )


# ----------------------------------------------------------------------
# 对外入口
# ----------------------------------------------------------------------

# 体检页需要展示状态的配置项。只读展示，不参与判定。
SNAPSHOT_KEYS = (
    "context_control.enable_conversation_cleanup",
    "l1_buffer.enable",
    "extras.pure_at_reply.enable",
    "proactive.enabled",
    "proactive.proactive_enabled",
    "proactive.private_enabled",
    "proactive.stats_enabled",
    "emotion.enable",
    "emotion.inject",
    "emotion.idle_check",
    "emotion.debug",
    "kb.enable",
    "kb.note_degraded",
    "l1_buffer.image_parsing.enable",
    "l1_buffer.image_parsing.provider",
)


def build_snapshot(config: Any) -> Dict[str, Any]:
    """取相关配置项的当前值，供前端展示状态与置灰。"""
    snap: Dict[str, Any] = {}
    for key in SNAPSHOT_KEYS:
        value = _get(config, key)
        if value is None:
            continue
        # bool 保持 bool；字符串（如 provider）原样
        snap[key] = _as_bool(value) if isinstance(value, (bool, str)) and value in (True, False, "true", "false", "1", "0") else value
    return snap


def check_config(
    config: Any,
    host_settings: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """体检当前配置，返回冲突清单。

    Args:
        config: 配置对象（Config 包装器或 dict）。
        host_settings: 宿主平台设置快照，用于检测与宿主的冲突。
            目前用到 ``empty_mention_waiting``；拿不到可传 None，
            相关规则会降级为「无法确认」而非误报。

    Returns:
        ``{"ok": bool, "findings": [...], "counts": {...}, "config_snapshot": {...}}``
    """
    findings: List[Finding] = []

    for rule in (
        _rule_context_takeover_vs_l1,
        _rule_context_takeover_cost,
        lambda c: _rule_pure_at_vs_host_setting(c, host_settings),
        _rule_image_parsing,
        _rule_private_whitelist,
    ):
        try:
            got = rule(config)
            if got:
                findings.append(got)
        except Exception:
            # 单条规则异常不应让整个体检失败
            continue

    for rule_multi in (_rule_proactive_children, _rule_emotion_children, _rule_kb_children):
        try:
            findings.extend(rule_multi(config))
        except Exception:
            continue

    # 排序：error 优先，同级按 rule_id 稳定排序
    order = {SEVERITY_ERROR: 0, SEVERITY_WARNING: 1, SEVERITY_INFO: 2}
    findings.sort(key=lambda f: (order.get(f.severity, 9), f.rule_id))

    counts = {
        SEVERITY_ERROR: sum(1 for f in findings if f.severity == SEVERITY_ERROR),
        SEVERITY_WARNING: sum(1 for f in findings if f.severity == SEVERITY_WARNING),
        SEVERITY_INFO: sum(1 for f in findings if f.severity == SEVERITY_INFO),
    }

    try:
        snapshot = build_snapshot(config)
    except Exception:
        snapshot = {}

    return {
        "ok": counts[SEVERITY_ERROR] == 0,
        "findings": [f.to_dict() for f in findings],
        "counts": counts,
        "config_snapshot": snapshot,
    }
