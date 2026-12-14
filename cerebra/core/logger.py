"""日志模块：统一走 AstrBot 官方日志接口。

为什么不能用 logging.LoggerAdapter 包装
--------------------------------------
``astrbot.api.logger`` 是代理对象，它用 ``sys._getframe(1)`` 取**调用方模块名**，
再据此找到该模块所属插件，路由到 ``astrbot.plugin.<name>`` 日志器。

实测（见下方注释）用 ``logging.LoggerAdapter`` 包一层后，
到达代理时的 frame(1) 变成了 ``logging`` 模块内部，代理无法识别插件，
**永远回退到全局 ``astrbot`` 日志器**——「按插件独立设置日志级别」的能力丢失。

    # 实测输出：
    #   直接调用代理      -> frame(1) module=__main__        （能识别调用方）
    #   经 LoggerAdapter -> frame(1) module=logging         （丢失调用方）

所以本模块**直接暴露官方代理对象**，不做包装。模块前缀改由调用方传入
``extra={"prefix": ...}`` 不现实（代理不支持），因此改为：

- ``get_logger(submodule)`` 返回一个**薄包装**：只在自己身上保存前缀，
  真正输出时**直接调用官方代理**，保证栈帧正确。

包装类不继承 LoggerAdapter，而是实现日志方法并在方法内直接引用
``astrbot.api.logger``——此时栈帧是包装类方法所在模块（本模块），
仍然不是调用方模块，但**本模块属于插件包内**，代理能通过
``module_name.startswith(package + ".")`` 命中本插件。

这一点是成立的：本模块的 ``__name__`` 是
``data.plugins.astrbot_plugin_cerebra.cerebra.core.logger``，
以 ``data.plugins.astrbot_plugin_cerebra.`` 开头，代理的
``_PLUGIN_MODULE_ROOTS`` 分支能正确解析到本插件日志器。

结论：包装类方法内直接调代理是安全的；用 LoggerAdapter 不安全。
"""

from typing import Dict

# 官方接口：所有日志调用最终都经由它路由到本插件的专用日志器
from astrbot.api import logger as _official


class _PrefixedLogger:
    """给日志消息加 ``[cerebra:{submodule}]`` 前缀的薄包装。

    不继承 ``logging.LoggerAdapter``——那会让代理取不到调用方插件
    （见模块文档的实测说明）。所有方法内部**直接调用官方代理**，
    保证栈帧落在本模块，代理可据此解析到本插件。

    Args:
        submodule: 子模块名，用于拼接前缀。
    """

    __slots__ = ("_submodule", "_prefix")

    def __init__(self, submodule: str) -> None:
        self._submodule = submodule
        self._prefix = f"[cerebra:{submodule}]"

    # ---- 日志方法：每个都直接调官方代理 ----

    def debug(self, msg, *args, **kwargs):
        _official.debug(f"{self._prefix} {msg}", *args, **kwargs)

    def info(self, msg, *args, **kwargs):
        _official.info(f"{self._prefix} {msg}", *args, **kwargs)

    def warning(self, msg, *args, **kwargs):
        _official.warning(f"{self._prefix} {msg}", *args, **kwargs)

    def error(self, msg, *args, **kwargs):
        _official.error(f"{self._prefix} {msg}", *args, **kwargs)

    def critical(self, msg, *args, **kwargs):
        _official.critical(f"{self._prefix} {msg}", *args, **kwargs)

    def exception(self, msg, *args, **kwargs):
        _official.exception(f"{self._prefix} {msg}", *args, **kwargs)

    def log(self, level, msg, *args, **kwargs):
        _official.log(level, f"{self._prefix} {msg}", *args, **kwargs)

    # ---- 兼容常用查询方法 ----

    def isEnabledFor(self, level) -> bool:
        return _official.isEnabledFor(level)

    @property
    def prefix(self) -> str:
        return self._prefix


_logger_cache: Dict[str, _PrefixedLogger] = {}


def get_logger(submodule: str) -> _PrefixedLogger:
    """获取带模块前缀的日志器。

    Args:
        submodule: 子模块名称，如 ``"config"``、``"summarizer"``。

    Returns:
        带 ``[cerebra:{submodule}]`` 前缀的日志包装器。

    Raises:
        ValueError: ``submodule`` 为空。

    Notes:
        底层是 ``astrbot.api.logger``，日志归属与级别由 AstrBot 按插件管理。
        包装器按子模块缓存，避免重复创建。
    """
    if not submodule:
        raise ValueError("submodule 参数不能为空")

    cached = _logger_cache.get(submodule)
    if cached is not None:
        return cached

    wrapper = _PrefixedLogger(submodule)
    _logger_cache[submodule] = wrapper
    return wrapper
