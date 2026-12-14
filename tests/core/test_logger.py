"""日志模块测试。

核心约束（插件市场审核要求）：
1. 底层必须走 ``astrbot.api.logger``，不得自建 ``logging.getLogger``
2. 不得用 ``logging.LoggerAdapter`` 包装——实测它会破坏代理的栈帧解析，
   导致日志落到全局 astrbot logger，丢失按插件独立设置级别能力
"""

import logging

from astrbot_plugin_cerebra.cerebra.core.logger import (
    _PrefixedLogger,
    get_logger,
)


class TestLogger:
    def test_get_logger_returns_prefixed_logger(self):
        logger = get_logger("test_module")
        assert isinstance(logger, _PrefixedLogger)

    def test_prefix_format(self):
        logger = get_logger("test_module")
        assert logger.prefix == "[cerebra:test_module]"

    def test_different_modules_get_different_instances(self):
        logger1 = get_logger("module1")
        logger2 = get_logger("module2")
        assert logger1 is not logger2
        assert "module1" in logger1.prefix
        assert "module2" in logger2.prefix

    def test_same_module_is_cached(self):
        logger1 = get_logger("cache_test")
        logger2 = get_logger("cache_test")
        assert logger1 is logger2

    def test_empty_submodule_raises(self):
        try:
            get_logger("")
        except ValueError:
            return
        raise AssertionError("空 submodule 应当抛 ValueError")

    def test_not_a_logging_adapter(self):
        """不得是 LoggerAdapter：它会破坏 astrbot.api.logger 的栈帧解析。

        实测证据：经 LoggerAdapter 调用时代理的 frame(1) 变成 logging 模块，
        代理无法识别插件，日志落到全局 logger。
        """
        logger = get_logger("not_adapter_test")
        assert not isinstance(logger, logging.LoggerAdapter), (
            "日志器是 LoggerAdapter，会破坏 astrbot.api.logger 的插件路由"
        )

    def test_does_not_create_own_logger(self):
        """源码不得出现 logging.getLogger，必须引用 astrbot.api.logger。"""
        from pathlib import Path

        import astrbot_plugin_cerebra

        pkg_dir = Path(list(astrbot_plugin_cerebra.__path__)[0])
        src = pkg_dir / "cerebra" / "core" / "logger.py"
        assert src.exists(), f"找不到 logger.py：{src}"

        body = src.read_text(encoding="utf-8-sig")

        # 跳过注释与文档字符串（文档里会提到这些写法做对比）
        code_lines = []
        in_docstring = False
        for line in body.splitlines():
            stripped = line.strip()
            if stripped.count('"""') % 2 == 1:
                in_docstring = not in_docstring
                continue
            if in_docstring or stripped.startswith("#"):
                continue
            code_lines.append(line)
        code = "\n".join(code_lines)

        assert "logging.getLogger" not in code, (
            "logger.py 使用了 logging.getLogger，必须改用 astrbot.api.logger"
        )
        assert "from astrbot.api import logger" in body, (
            "logger.py 没有引用 astrbot.api.logger"
        )
        # 关键：代码里不得使用 LoggerAdapter
        assert "LoggerAdapter" not in code, (
            "logger.py 使用了 logging.LoggerAdapter，会破坏插件日志路由"
        )

    def test_logging_methods_are_complete(self):
        """常用日志方法必须齐全，否则调用方会 AttributeError。"""
        logger = get_logger("methods_test")
        for name in (
            "debug",
            "info",
            "warning",
            "error",
            "critical",
            "exception",
            "log",
            "isEnabledFor",
        ):
            assert hasattr(logger, name), f"缺少日志方法：{name}"

    def test_is_enabled_for_works(self):
        logger = get_logger("enabled_test")
        assert logger.isEnabledFor(logging.DEBUG) in (True, False)
