"""主动回复判断模型适配：把 AstrBot「判断」Provider 的结构化答案映射为 Decision。

判断 Provider（DecisionProvider）只能回答 choice / boolean / score，不生成
自由文本。因此本模块把原有「统一决策」拆成几个结构化问题：

- action: 是否发言（choice: speak / none）
- cooldown: 不发言时是否需要冷却（choice: 0/10/30/60/120 分钟）
- drifted: 之前关注的线索是否已漂移（boolean）
- topic_source（仅 initiate）: 主动发起依据（choice: recent_context / time_context /
  shared_interest / none）

回复正文、观察摘要、关注关键词等仍由后续对话模型/状态机生成或保持；
找不到依据时宁可选择不发言。所有问题打包为一次 Provider 调用。
"""

from __future__ import annotations

from typing import Any, Dict

_INITIATE_SOURCES = {"recent_context", "time_context", "shared_interest"}
_COOLDOWN_CHOICES = ("0", "10", "30", "60", "120")

_TOPIC_BY_SOURCE = {
    "recent_context": "顺着最近对话中尚未聊完的线索，自然地抛出一个问题或补充",
    "time_context": "结合当前时间与群聊氛围，开启一个贴合此刻的轻松话题",
    "shared_interest": "围绕群成员的共同兴趣，开启一个大家容易接上的轻松话题",
}
_WHY_NOW_BY_SOURCE = {
    "recent_context": "最近对话中还有未完的线索，适合顺着继续聊下去。",
    "time_context": "结合当前时间与群聊氛围，此刻有自然契机开启话题。",
    "shared_interest": "群成员有共同兴趣，可以围绕它自然开启话题。",
}


class JudgeResponseError(RuntimeError):
    """判断模型返回了无法映射为 Decision 的结果。"""


def build_judge_state(user_prompt: str, system_prompt: str) -> str:
    """把原决策 prompt 转成判断模型的 state 文本。

    去掉原来要求模型输出 JSON 的段落（判断模型只需回答结构化问题），
    保留意愿/规则说明与全部上下文。
    """
    guidance = str(system_prompt or "")
    for marker in ("以严格的 JSON 格式输出", "输出格式："):
        if marker in guidance:
            guidance = guidance.split(marker, 1)[0]
            break
    guidance = guidance.strip()
    user = str(user_prompt or "").strip()
    if guidance:
        return f"【判断说明】\n{guidance}\n\n【当前群聊与任务】\n{user}"
    return user


def build_judge_questions(motive: str) -> Dict[str, Any]:
    """构造一次判断请求的 questions 规格（普通 dict，无宿主依赖）。"""
    if motive == "watch":
        return {
            "drifted": {
                "type": "boolean",
                "instructions": "之前关注的线程/话题是否已经明显偏离或结束？",
                "criteria": {
                    "true": "已明显偏离或结束，不应继续关注",
                    "false": "仍在延续，可以继续关注",
                },
            },
        }

    questions: Dict[str, Any] = {
        "action": {
            "type": "choice",
            "instructions": (
                "根据 state 中的群聊上下文、本次决策动机和发言意愿，"
                "判断此刻是否应该发言。只选择最符合上下文的一个选项。"
            ),
            "criteria": {
                "speak": "此刻适合发言：按照当前动机自然加入或发起对话",
                "none": "此刻不应发言：保持沉默，不打断或不主动开口",
            },
        },
        "cooldown": {
            "type": "choice",
            "instructions": (
                "如果你选择不发言（action=none），为这个群设置多长的冷却时间？"
                "如果认为应发言，或只是本轮暂不发言、无需额外冷却，选择 0。"
            ),
            "criteria": {
                "0": "无需冷却（0 分钟）",
                "10": "冷却约 10 分钟",
                "30": "冷却约 30 分钟",
                "60": "冷却约 60 分钟",
                "120": "冷却约 120 分钟",
            },
        },
        "drifted": {
            "type": "boolean",
            "instructions": "之前关注的线程/话题是否已经明显偏离或结束？",
            "criteria": {
                "true": "已明显偏离或结束",
                "false": "没有明显偏离，仍在延续",
            },
        },
    }
    if motive == "initiate":
        questions["topic_source"] = {
            "type": "choice",
            "instructions": (
                "如果决定主动发起（action=speak），本次发言最依赖哪一种依据？"
                "若没有可靠依据，选择 none（此时仍不应发言）。"
            ),
            "criteria": {
                "recent_context": "最近对话中留有未完线索",
                "time_context": "当前时间/时段提供了自然契机",
                "shared_interest": "群成员有可用的共同兴趣",
                "none": "没有自然契机，不应主动发起",
            },
        }
    return questions


def _choice(answer: Any) -> str:
    if not isinstance(answer, dict) or answer.get("type") != "choice":
        raise JudgeResponseError("判断模型缺少 choice 答案")
    choice = str(answer.get("choice") or "").strip()
    if not choice:
        raise JudgeResponseError("判断模型的 choice 为空")
    return choice


def _probability(answer: Any) -> float:
    if not isinstance(answer, dict):
        raise JudgeResponseError("判断模型缺少 boolean 答案")
    try:
        return float(answer.get("probability"))
    except (TypeError, ValueError) as exc:
        raise JudgeResponseError("判断模型的 boolean 概率非法") from exc


def judge_answers_to_decision(answers: Dict[str, Any], motive: str) -> Any:
    """把判断模型的结构化答案映射为 ``Decision``。

    Returns:
        ``models.Decision`` 实例（延迟导入避免循环依赖）。
    """
    from .parser import Decision

    if not isinstance(answers, dict) or not answers:
        raise JudgeResponseError("判断模型返回空结果")

    if motive == "watch":
        drifted = False
        if answers.get("drifted") is not None:
            drifted = _probability(answers.get("drifted")) >= 0.5
        return Decision(
            action="none",
            mode="watch",
            drifted=drifted,
        )

    action_choice = _choice(answers.get("action")).lower()
    if action_choice not in ("speak", "none"):
        raise JudgeResponseError(f"未知 action：{action_choice}")
    drifted = False
    if answers.get("drifted") is not None:
        drifted = _probability(answers.get("drifted")) >= 0.5

    topic = ""
    why_now = ""
    topic_source = ""
    action = action_choice

    if motive == "initiate" and action == "speak":
        try:
            source = _choice(answers.get("topic_source")).lower()
        except JudgeResponseError:
            source = "none"
        if source not in _INITIATE_SOURCES:
            action = "none"
        else:
            topic_source = source
            topic = _TOPIC_BY_SOURCE[source]
            why_now = _WHY_NOW_BY_SOURCE[source]

    if drifted:
        action = "none"
        topic = ""
        why_now = ""
        topic_source = ""

    cooldown_minutes = 0
    if action != "speak":
        try:
            cooldown_choice = _choice(answers.get("cooldown"))
        except JudgeResponseError:
            cooldown_choice = "0"
        if cooldown_choice in _COOLDOWN_CHOICES:
            cooldown_minutes = int(cooldown_choice)

    return Decision(
        action=action,
        mode=motive,
        message="",
        topic=topic,
        why_now=why_now,
        topic_source=topic_source,
        observation="",
        watch=[],
        watch_keywords=[],
        why="",
        drifted=drifted,
        cooldown_minutes=cooldown_minutes,
        parse_failed=False,
    )
