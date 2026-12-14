"""配置体检规则测试。

每条规则单独测「命中」与「不命中」，避免规则写得太宽导致满屏误报，
或写得太窄导致真冲突漏检。
"""

import pytest

from astrbot_plugin_cerebra.cerebra.config.health_check import (
    SEVERITY_ERROR,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    check_config,
)


def _cfg(**kwargs):
    """构造一个最小配置对象：点分键 -> 值。"""
    return dict(kwargs)


def _ids(result):
    return [f["rule_id"] for f in result["findings"]]


# ----------------------------------------------------------------------
# 上下文接管 vs L1
# ----------------------------------------------------------------------


class TestContextTakeoverVsL1:
    def test_hit_when_takeover_on_and_l1_off(self):
        cfg = _cfg(
            **{
                "context_control.enable_conversation_cleanup": True,
                "l1_buffer.enable": False,
            }
        )
        result = check_config(cfg)
        assert "context_takeover_without_l1" in _ids(result)
        finding = next(
            f for f in result["findings"] if f["rule_id"] == "context_takeover_without_l1"
        )
        assert finding["severity"] == SEVERITY_ERROR
        # 必须同时指向两个配置项，前端才能把两者都标出来
        assert set(finding["keys"]) == {
            "context_control.enable_conversation_cleanup",
            "l1_buffer.enable",
        }
        assert result["ok"] is False

    def test_no_hit_when_both_on(self):
        cfg = _cfg(
            **{
                "context_control.enable_conversation_cleanup": True,
                "l1_buffer.enable": True,
            }
        )
        assert "context_takeover_without_l1" not in _ids(check_config(cfg))

    def test_no_hit_when_takeover_off(self):
        """关掉接管时，L1 关着也不算冲突——此时用宿主内置历史。"""
        cfg = _cfg(
            **{
                "context_control.enable_conversation_cleanup": False,
                "l1_buffer.enable": False,
            }
        )
        assert "context_takeover_without_l1" not in _ids(check_config(cfg))


# ----------------------------------------------------------------------
# 纯 @ 回复 vs 宿主设置
# ----------------------------------------------------------------------


class TestPureAtVsHost:
    def test_hit_when_host_waiting_on(self):
        cfg = _cfg(**{"extras.pure_at_reply.enable": True})
        result = check_config(cfg, host_settings={"empty_mention_waiting": True})
        assert "pure_at_blocked_by_host" in _ids(result)

    def test_no_hit_when_host_waiting_off(self):
        cfg = _cfg(**{"extras.pure_at_reply.enable": True})
        result = check_config(cfg, host_settings={"empty_mention_waiting": False})
        assert "pure_at_blocked_by_host" not in _ids(result)

    def test_warn_when_host_unknown(self):
        """拿不到宿主设置时降级为「无法确认」，不误报为错误。"""
        cfg = _cfg(**{"extras.pure_at_reply.enable": True})
        result = check_config(cfg, host_settings=None)
        assert "pure_at_host_setting_unknown" in _ids(result)
        finding = next(
            f
            for f in result["findings"]
            if f["rule_id"] == "pure_at_host_setting_unknown"
        )
        assert finding["severity"] == SEVERITY_WARNING
        # 警告不阻断 ok
        assert result["ok"] is True

    def test_no_hit_when_pure_at_off(self):
        cfg = _cfg(**{"extras.pure_at_reply.enable": False})
        result = check_config(cfg, host_settings={"empty_mention_waiting": True})
        assert "pure_at_blocked_by_host" not in _ids(result)


# ----------------------------------------------------------------------
# 主动回复主开关
# ----------------------------------------------------------------------


class TestProactiveMasterSwitch:
    def test_hit_when_master_off_but_child_on(self):
        cfg = _cfg(
            **{
                "proactive.enabled": False,
                "proactive.proactive_enabled": True,
            }
        )
        result = check_config(cfg)
        assert "proactive_master_off" in _ids(result)
        finding = next(f for f in result["findings"] if f["rule_id"] == "proactive_master_off")
        assert "proactive.enabled" in finding["keys"]
        assert "proactive.proactive_enabled" in finding["keys"]

    def test_no_hit_when_master_on(self):
        cfg = _cfg(
            **{
                "proactive.enabled": True,
                "proactive.proactive_enabled": True,
            }
        )
        assert "proactive_master_off" not in _ids(check_config(cfg))

    def test_no_hit_when_all_children_off(self):
        cfg = _cfg(
            **{
                "proactive.enabled": False,
                "proactive.proactive_enabled": False,
                "proactive.private_enabled": False,
                "proactive.stats_enabled": False,
            }
        )
        assert "proactive_master_off" not in _ids(check_config(cfg))

    def test_multiple_children_listed(self):
        cfg = _cfg(
            **{
                "proactive.enabled": False,
                "proactive.proactive_enabled": True,
                "proactive.private_enabled": True,
            }
        )
        finding = next(
            f
            for f in check_config(cfg)["findings"]
            if f["rule_id"] == "proactive_master_off"
        )
        assert "proactive.proactive_enabled" in finding["keys"]
        assert "proactive.private_enabled" in finding["keys"]


# ----------------------------------------------------------------------
# 情绪 / 知识层主开关
# ----------------------------------------------------------------------


class TestEmotionKbChildren:
    def test_emotion_off_with_inject_on(self):
        cfg = _cfg(**{"emotion.enable": False, "emotion.inject": True})
        result = check_config(cfg)
        assert "emotion_enable_off" in _ids(result)

    def test_emotion_on_no_finding(self):
        cfg = _cfg(**{"emotion.enable": True, "emotion.inject": True})
        assert "emotion_enable_off" not in _ids(check_config(cfg))

    def test_kb_off_with_note_on(self):
        cfg = _cfg(**{"kb.enable": False, "kb.note_degraded": True})
        result = check_config(cfg)
        assert "kb_enable_off" in _ids(result)


# ----------------------------------------------------------------------
# 其他
# ----------------------------------------------------------------------


class TestContextTakeoverCost:
    """开启清空内置历史时，必须提示缓存代价（审核关注点）。"""

    def test_info_when_takeover_enabled(self):
        cfg = _cfg(
            **{
                "context_control.enable_conversation_cleanup": True,
                "l1_buffer.enable": True,
            }
        )
        result = check_config(cfg)
        assert "context_takeover_cache_cost" in _ids(result)
        finding = next(
            f for f in result["findings"] if f["rule_id"] == "context_takeover_cache_cost"
        )
        assert finding["severity"] == SEVERITY_INFO
        # info 不阻断 ok
        assert result["ok"] is True

    def test_no_info_when_takeover_disabled(self):
        cfg = _cfg(**{"context_control.enable_conversation_cleanup": False})
        assert "context_takeover_cache_cost" not in _ids(check_config(cfg))


class TestPrivateWhitelist:
    def test_hit_when_enabled_but_empty(self):
        cfg = _cfg(
            **{
                "proactive.private_enabled": True,
                "proactive.private_whitelist": [],
            }
        )
        assert "private_enabled_empty_whitelist" in _ids(check_config(cfg))

    def test_no_hit_when_whitelist_filled(self):
        cfg = _cfg(
            **{
                "proactive.private_enabled": True,
                "proactive.private_whitelist": ["123"],
            }
        )
        assert "private_enabled_empty_whitelist" not in _ids(check_config(cfg))

    def test_accepts_comma_string(self):
        cfg = _cfg(
            **{
                "proactive.private_enabled": True,
                "proactive.private_whitelist": "123, 456",
            }
        )
        assert "private_enabled_empty_whitelist" not in _ids(check_config(cfg))


class TestImageParsing:
    def test_info_when_off_with_provider(self):
        cfg = _cfg(
            **{
                "l1_buffer.image_parsing.enable": False,
                "l1_buffer.image_parsing.provider": "openai",
            }
        )
        result = check_config(cfg)
        assert "image_parsing_off_with_provider" in _ids(result)
        finding = next(
            f
            for f in result["findings"]
            if f["rule_id"] == "image_parsing_off_with_provider"
        )
        assert finding["severity"] == SEVERITY_INFO


class TestRobustness:
    def test_empty_config_does_not_crash(self):
        result = check_config({})
        assert isinstance(result["findings"], list)
        assert "counts" in result

    def test_none_config_does_not_crash(self):
        result = check_config(None)
        assert isinstance(result["findings"], list)

    def test_string_bools_are_coerced(self):
        cfg = _cfg(
            **{
                "context_control.enable_conversation_cleanup": "true",
                "l1_buffer.enable": "false",
            }
        )
        assert "context_takeover_without_l1" in _ids(check_config(cfg))

    def test_sorted_error_first(self):
        cfg = _cfg(
            **{
                "context_control.enable_conversation_cleanup": True,
                "l1_buffer.enable": False,
                "l1_buffer.image_parsing.enable": False,
                "l1_buffer.image_parsing.provider": "x",
            }
        )
        result = check_config(cfg)
        severities = [f["severity"] for f in result["findings"]]
        assert severities == sorted(
            severities, key=lambda s: {"error": 0, "warning": 1, "info": 2}[s]
        )

    def test_ok_reflects_error_presence(self):
        ok_cfg = _cfg(
            **{
                "context_control.enable_conversation_cleanup": True,
                "l1_buffer.enable": True,
            }
        )
        assert check_config(ok_cfg)["ok"] is True

        bad_cfg = _cfg(
            **{
                "context_control.enable_conversation_cleanup": True,
                "l1_buffer.enable": False,
            }
        )
        assert check_config(bad_cfg)["ok"] is False
