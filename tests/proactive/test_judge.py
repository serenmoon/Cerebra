"""判断模型适配测试：结构化问题、答案映射与保守默认值。"""

import pytest

from astrbot_plugin_cerebra.cerebra.proactive.judge import (
    JudgeResponseError,
    build_judge_questions,
    build_judge_state,
    judge_answers_to_decision,
)


def _answers(action="speak", cooldown="0", drifted=0.1, source="recent_context"):
    data = {
        "action": {"type": "choice", "choice": action},
        "cooldown": {"type": "choice", "choice": cooldown},
        "drifted": {"type": "boolean", "probability": drifted},
    }
    if source is not None:
        data["topic_source"] = {"type": "choice", "choice": source}
    return data


def test_questions_are_structured_and_initiate_adds_source():
    base = build_judge_questions("chime_in")
    assert set(base) == {"action", "cooldown", "drifted"}
    assert base["action"]["type"] == "choice"
    assert base["drifted"]["type"] == "boolean"

    initiate = build_judge_questions("initiate")
    assert "topic_source" in initiate
    assert set(initiate["topic_source"]["criteria"]) == {
        "recent_context",
        "time_context",
        "shared_interest",
        "none",
    }

    # watch 只判断是否还值得关注，不要求发言决策
    assert set(build_judge_questions("watch")) == {"drifted"}


def test_state_strips_json_output_contract_but_keeps_guidance_and_context():
    state = build_judge_state(
        "群聊上下文ABC",
        "你正在观察群聊。\n以严格的 JSON 格式输出，不要输出其他任何内容。\n格式...",
    )
    assert "群聊上下文ABC" in state
    assert "JSON" not in state.split("【当前群聊与任务】", 1)[1]


def test_initiate_speak_builds_generic_topic_and_why_now():
    decision = judge_answers_to_decision(_answers(source="recent_context"), "initiate")
    assert decision.should_speak is True
    assert decision.topic_source == "recent_context"
    assert decision.topic and decision.why_now
    assert decision.cooldown_minutes == 0


def test_initiate_without_source_becomes_none():
    decision = judge_answers_to_decision(_answers(source="none"), "initiate")
    assert decision.should_speak is False
    assert decision.topic == "" and decision.why_now == ""


def test_none_with_cooldown_maps_choice_to_minutes():
    decision = judge_answers_to_decision(
        _answers(action="none", cooldown="30"), "chime_in"
    )
    assert decision.action == "none"
    assert decision.cooldown_minutes == 30


def test_drifted_overrides_speak():
    decision = judge_answers_to_decision(
        _answers(action="speak", drifted=0.8), "follow_up"
    )
    assert decision.should_speak is False
    assert decision.drifted is True


def test_watch_maps_to_none_and_drifted():
    decision = judge_answers_to_decision(
        {"drifted": {"type": "boolean", "probability": 0.7}}, "watch"
    )
    assert decision.action == "none"
    assert decision.drifted is True


def test_unknown_action_raises():
    with pytest.raises(JudgeResponseError):
        judge_answers_to_decision(
            {"action": {"type": "choice", "choice": "maybe"}}, "chime_in"
        )
