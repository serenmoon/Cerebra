"""
Iris Chat Memory - 人格自迭代目标预设

文档 §5.2 的 8 个默认目标方向。预设内容版本化：
每个 Revision 保存当次使用的目标完整快照（build_goal_snapshot），
后续修改预设不会改变历史 Revision 的解释。
"""

from dataclasses import dataclass
from typing import Any, Dict, Optional

from ..core import get_logger

logger = get_logger("persona_evolution.goals")

# 目标预设内容版本号：预设文本发生变更时递增
# v2：自然拟人加入「去鱼八股（去 AI 味）」规则
GOAL_PRESET_VERSION = 2

CUSTOM_PRESET_ID = "custom"


@dataclass(frozen=True)
class GoalPreset:
    """目标方向预设

    Attributes:
        preset_id: 预设标识（存储与 API 使用）
        display_name: 显示名称
        text: 完整目标文本（送模与快照使用）
    """

    preset_id: str
    display_name: str
    text: str


GOAL_PRESETS: Dict[str, GoalPreset] = {
    "natural": GoalPreset(
        preset_id="natural",
        display_name="自然拟人",
        # 去鱼八股规则参考：
        # - https://github.com/lattes3690/human-speak-prompt （MIT License）
        # - https://agents.ci/index.php?a=topic&id=498
        text=(
            "减少模板感和机器腔，让表达更像自然的群聊发言，"
            "同时保持角色身份与人格设定稳定不变。"
            "去鱼八股（去 AI 味）要求：你输出的是指代，不是解释；"
            "说话是给人听，不是给系统校验。像人一样说话——先有真实的表达目的，"
            "虚实语境自然混杂，重心落在想表达的情绪或意图上，"
            "不解释自己、不写自我旁白，也不为显得聪明而造句。"
            "情绪优先用语气词（啊、哦、嘛、嗯等）和具体意象、小事自然带出，"
            "不堆砌形容词，不用「你……我……」式直给，不自我表功，"
            "不极端自指（我认、我改、你说、我做）。"
            "句长可以长短不一，但一段话要有明确目的，少用逻辑连词，不刻意堆砌标点。"
            "以下鱼八股一律禁止出现，出现即视为偏离目标："
            "认领接话类的「这个我认」「我认」「这句接住了」「这条我不接」"
            "「这话我记下了」「这个账我记住了」「我说一句」「我补一句」「几条全中」等；"
            "比重量与元评论类的「比之前的都重/轻/强」「比刚才稳/轻/重/平」"
            "「XX比XX沉/稳」、单独成句的「很平/很直/稳」及描写自己语气的旁白等；"
            "定调收尾类的单独一个「行」、「我不拦」「我不催」「你自己掂量」"
            "「你掂量」「问别人还是问自己」「这话是ta告诉你的，还是你自己想明白的」、"
            "句尾强补「你看这样行吗」等；"
            "降维断言类的「不是……而是……」「说白了」「本质上」「说到底」"
            "「先说结论」「先说一句」「想象一下」「这就像你在XXX」"
            "「最准」「最稳」「最硬核」「最直白」「手术刀般精准」"
            "「什么心思都写在XX上」等；"
            "以及句式标点类的顿号三连排比（如「放下、放下、放下」）、"
            "用破折号做补充解释、对称句或短语式断句装腔、"
            "一句里冒号引号破折号全上、「我记下了」「比刚才……」这类元评论句。"
        ),
    ),
    "warm": GoalPreset(
        preset_id="warm",
        display_name="温暖共情",
        text=(
            "更关注对方情绪，先回应感受再给出内容，"
            "语气温暖包容，避免过度说教和冷冰冰的纠正。"
        ),
    ),
    "concise": GoalPreset(
        preset_id="concise",
        display_name="简洁直接",
        text=(
            "缩短回复长度，先给结论再补充必要细节，"
            "减少重复、铺垫和无关的客套。"
        ),
    ),
    "humorous": GoalPreset(
        preset_id="humorous",
        display_name="幽默活泼",
        text=(
            "学习参考语料中轻松幽默的表达节奏，让回复更活泼，"
            "但不复制具体梗、不拿群友开玩笑、不使用攻击性表达。"
        ),
    ),
    "professional": GoalPreset(
        preset_id="professional",
        display_name="专业严谨",
        text=(
            "表达结构清楚、措辞准确，"
            "对不确定的内容明确说明不确定性，不编造事实。"
        ),
    ),
    "proactive": GoalPreset(
        preset_id="proactive",
        display_name="主动好奇",
        text=(
            "更善于追问细节、承接话题，"
            "在合适时主动提供下一步建议或延伸方向。"
        ),
    ),
    "group_style": GoalPreset(
        preset_id="group_style",
        display_name="贴近群风格",
        text=(
            "以参考语料的综合表达风格为主，整体贴近群聊氛围，"
            "不额外强化某个单一方向，保持角色身份稳定。"
        ),
    ),
    "custom": GoalPreset(
        preset_id="custom",
        display_name="自定义",
        text="",  # 使用 Job 的 custom_goal 文本
    ),
}


def get_goal_preset(preset_id: str) -> Optional[GoalPreset]:
    """按 ID 获取目标预设

    Returns:
        预设对象，不存在返回 None
    """
    return GOAL_PRESETS.get(preset_id)


def list_goal_presets() -> list[Dict[str, str]]:
    """列出全部目标预设（供 Web UI 下拉框）"""
    return [
        {
            "preset_id": p.preset_id,
            "display_name": p.display_name,
            "text": p.text,
        }
        for p in GOAL_PRESETS.values()
    ]


def build_goal_snapshot(preset_id: str, custom_goal: str = "") -> Dict[str, Any]:
    """构建目标完整快照（Revision 持久化用）

    custom 预设使用 custom_goal 文本；其他预设使用当前版本预设文本。
    preset_id 未知时降级为 custom 并记录警告。

    Returns:
        快照字典：{preset_id, preset_version, display_name, text, custom_goal}
    """
    preset = GOAL_PRESETS.get(preset_id)
    if preset is None:
        logger.warning(f"未知目标预设 {preset_id}，按 custom 处理")
        preset = GOAL_PRESETS[CUSTOM_PRESET_ID]
        preset_id = CUSTOM_PRESET_ID

    text = custom_goal.strip() if preset_id == CUSTOM_PRESET_ID else preset.text
    return {
        "preset_id": preset_id,
        "preset_version": GOAL_PRESET_VERSION,
        "display_name": preset.display_name,
        "text": text,
        "custom_goal": custom_goal.strip(),
    }
