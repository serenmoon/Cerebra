"""画像历史好感度 → 情绪中枢一次性批量合并（0.7 / 0.3）。

背景
----
5.00.0 把好感度收归情绪中枢后，历史上画像侧（``profile.favorability``）与
情绪侧（``emotion.affection``）可能同时有值，且两套数值未按迁移公式合并。
本模块在情绪中枢初始化时执行一次批量合并：

- 只处理「画像 favorability > 0 且情绪中枢已有该用户记录」的用户；
- 公式：``new = old_affection × 0.7 + profile_favorability × 0.3``（钳制 0~100）；
- 只修改 ``emotion_user.affection``，不改双驱、轮次与画像 KV 历史值；
- 写前生成 JSON 备份文件；数据库内同时保存逐行备份表与完成标记；
- 幂等：完成标记存在（含已回滚状态）时不再自动执行；
- 失败时整个 SQLite 事务回滚，下次启动可安全重试。
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..config import get_config
from ..core import get_logger

logger = get_logger("emotion.favorability_merge")

FAVORABILITY_MERGE_MARKER = "favorability_merge_v1"
EMOTION_WEIGHT = 0.7
PROFILE_WEIGHT = 0.3


def _marker_value(status: str, count: int = 0) -> str:
    return json.dumps(
        {
            "status": status,
            "count": count,
            "emotion_weight": EMOTION_WEIGHT,
            "profile_weight": PROFILE_WEIGHT,
            "at": time.time(),
            "at_iso": datetime.now().isoformat(),
        },
        ensure_ascii=False,
    )


def rollback_marker_value() -> str:
    """回滚后写入的标记值：阻止下次启动又把回滚覆盖掉。"""
    return _marker_value("rolled_back")


def _write_json_atomic(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _pick_profile_value(group_values: Dict[str, float]) -> float:
    """同一用户跨群画像存在多个值时：优先全局 default，其次取最大值。"""
    default_values = [v for gid, v in group_values.items() if gid == "default"]
    if default_values:
        return max(default_values)
    return max(group_values.values())


async def merge_profile_favorability_once(
    profile_storage,
    emotion_storage,
    *,
    data_dir: Optional[Path] = None,
    owned_by_emotion: Optional[bool] = None,
    marker_key: str = FAVORABILITY_MERGE_MARKER,
) -> Dict[str, Any]:
    """执行一次画像好感度批量合并（幂等、带备份、可回滚）。"""
    if emotion_storage is None:
        return {"applied": 0, "considered": 0, "skipped": "emotion_unavailable"}
    if emotion_storage.get_meta(marker_key) is not None:
        return {"applied": 0, "considered": 0, "skipped": "already_done"}

    if owned_by_emotion is None:
        try:
            owned_by_emotion = bool(
                get_config().get("profile.favorability_owned_by_emotion", True)
            )
        except Exception:
            owned_by_emotion = True
    if not owned_by_emotion:
        return {"applied": 0, "considered": 0, "skipped": "ownership_disabled"}
    if profile_storage is None or not getattr(profile_storage, "is_available", False):
        return {"applied": 0, "considered": 0, "skipped": "profile_unavailable"}

    if data_dir is None:
        try:
            data_dir = get_config().data_dir
        except Exception:
            data_dir = None
    if data_dir is None:
        return {"applied": 0, "considered": 0, "skipped": "data_dir_unavailable"}

    # 收集画像侧 favorability > 0 的用户（按 persona 维度）
    try:
        personas = sorted(set(await profile_storage.list_known_personas()))
    except Exception as exc:
        logger.warning(f"读取画像 persona 列表失败，跳过好感度合并：{exc}")
        return {"applied": 0, "considered": 0, "skipped": "persona_list_failed"}

    updates: List[Dict[str, Any]] = []
    for persona_id in personas:
        try:
            users = await profile_storage.list_all_users(persona_id)
        except Exception as exc:
            logger.warning(f"读取画像用户列表失败，中止好感度合并（persona={persona_id}）：{exc}")
            return {
                "applied": 0,
                "considered": 0,
                "skipped": "profile_read_failed",
                "error": str(exc),
            }
        values_by_user: Dict[str, Dict[str, float]] = {}
        for item in users or []:
            user_id = str(item.get("user_id") or "").strip()
            if not user_id:
                continue
            group_id = str(item.get("group_id") or "default")
            try:
                profile = await profile_storage.get_user_profile(
                    user_id, group_id, persona_id
                )
            except Exception as exc:
                logger.warning(
                    f"读取用户画像失败，中止好感度合并："
                    f"persona={persona_id}, user={user_id}, group={group_id}: {exc}"
                )
                return {
                    "applied": 0,
                    "considered": 0,
                    "skipped": "profile_read_failed",
                    "error": str(exc),
                }
            if not profile:
                continue
            try:
                profile_value = float(getattr(profile, "favorability", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if profile_value <= 0:
                continue
            values_by_user.setdefault(user_id, {})[group_id] = profile_value

        for user_id in sorted(values_by_user):
            state = emotion_storage.get_user(user_id, persona_id)
            if state is None:
                continue
            profile_value = _pick_profile_value(values_by_user[user_id])
            old_affection = float(state.affection)
            new_affection = round(
                max(0.0, min(100.0, old_affection * EMOTION_WEIGHT + profile_value * PROFILE_WEIGHT)),
                2,
            )
            updates.append(
                {
                    "user_id": user_id,
                    "persona_id": persona_id,
                    "old_affection": old_affection,
                    "profile_favorability": profile_value,
                    "new_affection": new_affection,
                }
            )

    if not updates:
        emotion_storage.apply_favorability_merge(
            [], marker_key, _marker_value("applied", 0)
        )
        return {"applied": 0, "considered": 0, "skipped": "no_candidates"}

    backup_dir = Path(data_dir) / "emotion"
    backup_path = backup_dir / f"favorability_merge_backup_{time.time_ns()}.json"
    payload = {
        "created_at": datetime.now().isoformat(),
        "weights": {"emotion": EMOTION_WEIGHT, "profile": PROFILE_WEIGHT},
        "count": len(updates),
        "entries": updates,
    }
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(_write_json_atomic, backup_path, payload)
    except Exception as exc:
        logger.warning(f"好感度合并 JSON 备份失败，已中止迁移：{exc}")
        return {
            "applied": 0,
            "considered": len(updates),
            "skipped": "backup_failed",
            "error": str(exc),
        }

    try:
        applied = emotion_storage.apply_favorability_merge(
            updates, marker_key, _marker_value("applied", len(updates))
        )
    except Exception:
        logger.error("好感度批量合并写入失败，事务已回滚", exc_info=True)
        raise

    logger.info(
        f"画像历史好感度批量合并完成：候选 {len(updates)} 条，实际更新 {applied} 条，备份 {backup_path}"
    )
    return {
        "applied": applied,
        "considered": len(updates),
        "backup_file": str(backup_path),
        "skipped": "",
    }
