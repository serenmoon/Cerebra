"""配置体检 API 路由。

提供：
- 执行体检，返回冲突清单
- 供前端把有冲突的配置项标灰

宿主设置（``empty_mention_waiting``）无法从插件侧直接读取，
这里尽力尝试多种来源，读不到就降级为「无法确认」而非误报。
"""

from typing import Any, Dict, Optional

from quart import jsonify

from ...config import get_config
from ...config.health_check import check_config
from ...core import get_logger

logger = get_logger("web.health_check")

PLUGIN_NAME = "astrbot_plugin_cerebra"


async def _read_host_settings() -> Optional[Dict[str, Any]]:
    """尽力读取宿主平台设置。

    不同 AstrBot 版本暴露方式不一致，这里按优先级尝试：
    1. 全局配置里的 ``platform_settings``
    2. 宿主配置对象上的同名属性

    任何一步失败都返回 None（体检侧会降级为「无法确认」）。
    """
    try:
        from astrbot.core.config import AstrBotConfig  # type: ignore

        cfg = AstrBotConfig()
        ps = getattr(cfg, "platform_settings", None)
        if isinstance(ps, dict):
            return {"empty_mention_waiting": ps.get("empty_mention_waiting")}
    except Exception:
        pass

    try:
        from astrbot.core import astrbot_config  # type: ignore

        ps = getattr(astrbot_config, "platform_settings", None)
        if isinstance(ps, dict):
            return {"empty_mention_waiting": ps.get("empty_mention_waiting")}
    except Exception:
        pass

    return None


async def get_config_health():
    """执行配置体检。"""
    try:
        config = get_config()
        host = await _read_host_settings()
        result = check_config(config, host_settings=host)
        result["host_settings_available"] = host is not None
        return jsonify(result)
    except Exception as exc:
        logger.error(f"配置体检失败：{exc}", exc_info=True)
        return jsonify(
            {
                "ok": False,
                "findings": [],
                "counts": {"error": 0, "warning": 0, "info": 0},
                "error": str(exc),
            }
        )


def register_health_check_apis(context, plugin_name: str) -> None:
    """注册配置体检 API。"""
    prefix = f"/{plugin_name}"
    context.register_web_api(
        f"{prefix}/health/config",
        get_config_health,
        ["GET"],
        "配置体检",
    )
