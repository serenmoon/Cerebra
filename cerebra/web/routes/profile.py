"""
画像相关 API 路由

提供群聊画像和用户画像的管理接口：
- 群聊画像：查看和编辑
- 用户画像：查看和编辑
"""

from quart import jsonify, request
from ...config import get_config
from ...core import get_component_manager, get_logger
from ...emotion import EmotionComponent
from ...profile.models import profile_to_dict
from ...profile.storage import ProfileStorage
from typing import Any, Optional, Tuple
import os

logger = get_logger("web.profile")

PLUGIN_NAME = "astrbot_plugin_cerebra"

DEBUG_MODE = os.environ.get("IRIS_DEBUG", "").lower() in ("true", "1", "yes")


def get_profile_storage() -> Tuple[Optional[Any], Optional[Tuple]]:
    manager = get_component_manager()
    storage = manager.get_component("profile", ProfileStorage)

    if not storage or not storage.is_available:
        return None, (jsonify({"success": False, "error": "画像系统不可用"}), 503)

    return storage, None


def handle_exception(e: Exception, operation: str) -> Tuple[Any, int]:
    logger.error(f"{operation}失败：{e}", exc_info=True)

    if DEBUG_MODE:
        error_msg = str(e)
    else:
        error_msg = "服务器内部错误"

    return jsonify({"success": False, "error": error_msg}), 500


def _favorability_owned_by_emotion() -> bool:
    """好感度是否由情绪中枢统一维护（默认 true）。"""
    try:
        return bool(get_config().get("profile.favorability_owned_by_emotion", True))
    except Exception:
        return True


def _get_emotion_component(manager) -> Optional[EmotionComponent]:
    if manager is None:
        return None
    try:
        component = manager.get_component("emotion", EmotionComponent)
    except Exception:
        return None
    if component is None or not getattr(component, "is_available", False):
        return None
    return component


def _apply_effective_favorability(
    profile_data: dict, user_id: str, persona_id: str
) -> None:
    """把画像返回中的好感度统一为情绪中枢的当前值（若已有情绪记录）。

    画像侧 favorability 仅在情绪中枢不可用、归属开关关闭或用户尚无情绪
    记录时作为回退展示；一旦情绪中枢有记录，它就是唯一权威值。
    """
    profile_data["favorability_source"] = "profile"
    if not _favorability_owned_by_emotion():
        return
    emotion = _get_emotion_component(get_component_manager())
    if emotion is None:
        return
    state = emotion.get_recorded_user_state(user_id, persona_id)
    if state is None:
        return
    profile_data["favorability"] = round(float(state.affection), 2)
    profile_data["favorability_source"] = "emotion"


async def get_group_profile():
    try:
        group_id = request.args.get("group_id")
        if not group_id:
            return jsonify({"success": False, "error": "缺少 group_id 参数"}), 400

        persona_id = request.args.get("persona", "default")
        profile_storage, error = get_profile_storage()
        if error:
            return error

        profile = await profile_storage.get_group_profile(group_id, persona_id)

        if not profile:
            return jsonify({"success": True, "profile": {}})

        profile_data = profile_to_dict(profile)

        logger.info(f"获取群聊画像成功：group_id={group_id}")

        return jsonify({"success": True, "profile": profile_data})

    except Exception as e:
        return handle_exception(e, "获取群聊画像")


async def update_group_profile():
    try:
        data = await request.get_json()
        group_id = data.get("group_id") or request.args.get("group_id")

        if not group_id:
            return jsonify({"success": False, "error": "缺少 group_id 参数"}), 400

        if not data:
            return jsonify({"success": False, "error": "请求体不能为空"}), 400

        persona_id = request.args.get("persona", data.get("persona", "default"))
        profile_storage, error = get_profile_storage()
        if error:
            return error

        success = await profile_storage.update_group_profile(group_id, data, persona_id)

        if success:
            logger.info(f"更新群聊画像成功：group_id={group_id}")
            return jsonify({"success": True, "message": "画像已更新"})
        else:
            return jsonify({"success": False, "error": "更新失败"}), 500

    except Exception as e:
        return handle_exception(e, "更新群聊画像")


async def get_user_profile():
    try:
        user_id = request.args.get("user_id")
        if not user_id:
            return jsonify({"success": False, "error": "缺少 user_id 参数"}), 400

        group_id = request.args.get("group_id")

        persona_id = request.args.get("persona", "default")
        profile_storage, error = get_profile_storage()
        if error:
            return error

        profile = await profile_storage.get_user_profile(user_id, group_id, persona_id)

        if not profile:
            return jsonify({"success": True, "profile": {}})

        profile_data = profile_to_dict(profile)
        _apply_effective_favorability(profile_data, user_id, persona_id)

        logger.info(f"获取用户画像成功：user_id={user_id}, group_id={group_id}")

        return jsonify({"success": True, "profile": profile_data})

    except Exception as e:
        return handle_exception(e, "获取用户画像")


async def update_user_profile():
    try:
        data = await request.get_json()
        user_id = request.args.get("user_id") or (data or {}).get("user_id")
        if not user_id:
            return jsonify({"success": False, "error": "缺少 user_id 参数"}), 400

        group_id = request.args.get("group_id") or (data or {}).get("group_id")

        if not data:
            return jsonify({"success": False, "error": "请求体不能为空"}), 400

        persona_id = request.args.get("persona", data.get("persona", "default"))
        profile_storage, error = get_profile_storage()
        if error:
            return error

        # 好感度归属情绪中枢时，手工编辑必须写入情绪中枢（唯一写入点），
        # 否则画像页修改的只是已经停止演化的历史字段，两个页面会继续不一致。
        if data.get("favorability") is not None and _favorability_owned_by_emotion():
            try:
                value = float(data["favorability"])
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": "好感度必须为数字"}), 400
            if value < 0 or value > 100:
                return (
                    jsonify(
                        {"success": False, "error": "好感度需在 0-100 之间"}
                    ),
                    400,
                )
            data["favorability"] = value
            emotion = _get_emotion_component(get_component_manager())
            if emotion is not None and not emotion.set_affection(
                user_id, value, persona_id
            ):
                return (
                    jsonify({"success": False, "error": "更新情绪中枢好感度失败"}),
                    500,
                )

        success = await profile_storage.update_user_profile(
            user_id=user_id,
            group_id=group_id or "default",
            updates=data,
            persona_id=persona_id,
        )

        if success:
            logger.info(f"更新用户画像成功：user_id={user_id}, group_id={group_id}")
            return jsonify({"success": True, "message": "画像已更新"})
        else:
            return jsonify({"success": False, "error": "更新失败"}), 500

    except Exception as e:
        return handle_exception(e, "更新用户画像")


async def delete_group_profile():
    try:
        group_id = request.args.get("group_id") or (
            await request.get_json(silent=True) or {}
        ).get("group_id")
        if not group_id:
            return jsonify({"success": False, "error": "缺少 group_id 参数"}), 400
        persona_id = request.args.get("persona", "default")
        profile_storage, error = get_profile_storage()
        if error:
            return error

        success = await profile_storage.delete_group_profile(group_id, persona_id)

        if success:
            logger.info(f"删除群聊画像成功：group_id={group_id}")
            return jsonify({"success": True, "message": "群聊画像已删除"})
        else:
            return jsonify({"success": False, "error": "删除失败"}), 500

    except Exception as e:
        return handle_exception(e, "删除群聊画像")


async def delete_user_profile():
    try:
        body = await request.get_json(silent=True) or {}
        user_id = request.args.get("user_id") or body.get("user_id")
        if not user_id:
            return jsonify({"success": False, "error": "缺少 user_id 参数"}), 400

        # 同时从 query args 和 POST body 读取 group_id，
        # 前端 apiPost 发送 JSON body，此处此前只读 args 导致恒为 "default"
        group_id = request.args.get("group_id") or body.get("group_id") or "default"
        persona_id = request.args.get("persona", body.get("persona", "default"))

        profile_storage, error = get_profile_storage()
        if error:
            return error

        success = await profile_storage.delete_user_profile(
            user_id, group_id, persona_id
        )

        if success:
            logger.info(f"删除用户画像成功：user_id={user_id}, group_id={group_id}")
            return jsonify({"success": True, "message": "用户画像已删除"})
        else:
            return jsonify({"success": False, "error": "删除失败"}), 500

    except Exception as e:
        return handle_exception(e, "删除用户画像")


async def list_group_profiles():
    try:
        persona_id = request.args.get("persona", "default")
        profile_storage, error = get_profile_storage()
        if error:
            return error

        groups = await profile_storage.list_groups(persona_id)

        return jsonify({"success": True, "groups": groups})

    except Exception as e:
        return handle_exception(e, "获取群聊列表")


async def list_user_profiles():
    try:
        group_id = request.args.get("group_id")
        persona_id = request.args.get("persona", "default")

        profile_storage, error = get_profile_storage()
        if error:
            return error
        assert profile_storage is not None

        # 未指定 group_id 时返回所有群聊的用户（遍历 user_group_index），
        # 避免恒返回 "default" 群的用户导致隔离开启后看不到真实群聊的用户
        if group_id:
            users = await profile_storage.list_users(group_id, persona_id)
        else:
            users = await profile_storage.list_all_users(persona_id)

        return jsonify({"success": True, "users": users})

    except Exception as e:
        return handle_exception(e, "获取用户列表")


def register_profile_routes(context) -> None:
    prefix = f"/{PLUGIN_NAME}/profile"

    routes = [
        (f"{prefix}/group", get_group_profile, ["GET"], "获取群聊画像"),
        (f"{prefix}/group/update", update_group_profile, ["POST"], "更新群聊画像"),
        (f"{prefix}/group/delete", delete_group_profile, ["POST"], "删除群聊画像"),
        (f"{prefix}/user", get_user_profile, ["GET"], "获取用户画像"),
        (f"{prefix}/user/update", update_user_profile, ["POST"], "更新用户画像"),
        (f"{prefix}/user/delete", delete_user_profile, ["POST"], "删除用户画像"),
        (f"{prefix}/groups", list_group_profiles, ["GET"], "获取群聊列表"),
        (f"{prefix}/users", list_user_profiles, ["GET"], "获取用户列表"),
    ]

    for route, handler, methods, desc in routes:
        context.register_web_api(route, handler, methods, desc)
