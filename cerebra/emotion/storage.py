"""情绪状态的持久化。

与 `middcom/astrbot_plugin_affection` 的 JSON 文件方案不同，这里用 SQLite：

- 与 `l2_memory` / `l3_kg` / `learning` / `persona_evolution` 保持一致的存储形态；
- 支持按 `user_id` / `persona_id` 精确查询与删除（用户级清除时不会漏删）；
- 单文件 + WAL，崩溃后不易半写。

表结构：

- ``emotion_self``：机器人自身双驱，按 persona 隔离；
- ``emotion_user``：机器人对某用户的双驱与好感度，``(user_id, persona_id)`` 唯一。
"""

import json
import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional

from ..core import get_logger
from .models import SelfState, UserEmotionState

logger = get_logger("emotion.storage")

_SCHEMA_VERSION = 3

_SCHEMA = """
CREATE TABLE IF NOT EXISTS emotion_self (
    persona_id TEXT PRIMARY KEY,
    base_libido REAL NOT NULL DEFAULT 25.0,
    base_aggression REAL NOT NULL DEFAULT 25.0,
    current_libido REAL NOT NULL DEFAULT 25.0,
    current_aggression REAL NOT NULL DEFAULT 25.0,
    last_update REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS emotion_user (
    user_id TEXT NOT NULL,
    persona_id TEXT NOT NULL DEFAULT 'default',
    base_libido REAL NOT NULL DEFAULT 25.0,
    base_aggression REAL NOT NULL DEFAULT 25.0,
    current_libido REAL NOT NULL DEFAULT 25.0,
    current_aggression REAL NOT NULL DEFAULT 25.0,
    affection REAL NOT NULL DEFAULT 50.0,
    turn_count INTEGER NOT NULL DEFAULT 0,
    last_interaction REAL NOT NULL DEFAULT 0,
    last_update REAL NOT NULL DEFAULT 0,
    idle_triggered INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, persona_id)
);

CREATE INDEX IF NOT EXISTS idx_emotion_user_last
    ON emotion_user(last_interaction);
CREATE INDEX IF NOT EXISTS idx_emotion_user_persona
    ON emotion_user(persona_id);

CREATE TABLE IF NOT EXISTS emotion_user_alias_backup (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_user_id TEXT NOT NULL,
    target_user_id TEXT NOT NULL,
    persona_id TEXT NOT NULL,
    state_json TEXT NOT NULL,
    merged_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS emotion_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS emotion_favorability_merge_backup (
    user_id TEXT NOT NULL,
    persona_id TEXT NOT NULL,
    old_affection REAL NOT NULL,
    profile_favorability REAL NOT NULL,
    new_affection REAL NOT NULL,
    merged_at REAL NOT NULL,
    PRIMARY KEY (user_id, persona_id)
);
"""


class EmotionStorage:
    """情绪状态的 SQLite 存储。

    Args:
        db_path: 数据库文件路径。
    """

    def __init__(self, db_path: Path):
        self._db_path = Path(db_path)
        self._db: Optional[sqlite3.Connection] = None

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------

    def init_schema(self) -> None:
        """建表并设置 schema 版本。"""
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=5000")
        self._db.executescript(_SCHEMA)
        self._db.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
        self._db.commit()

    def close(self) -> None:
        """关闭数据库连接。"""
        if self._db is not None:
            try:
                self._db.commit()
            except Exception:
                pass
            try:
                self._db.close()
            except Exception:
                pass
            self._db = None

    # ------------------------------------------------------------------
    # 自身状态
    # ------------------------------------------------------------------

    def get_self(self, persona_id: str = "default") -> SelfState:
        """读取机器人自身状态，不存在时返回默认值（不写库）。"""
        if self._db is None:
            return SelfState()
        row = self._db.execute(
            "SELECT * FROM emotion_self WHERE persona_id = ?", (persona_id,)
        ).fetchone()
        if row is None:
            return SelfState()
        return SelfState(
            base_libido=row["base_libido"],
            base_aggression=row["base_aggression"],
            current_libido=row["current_libido"],
            current_aggression=row["current_aggression"],
            last_update=row["last_update"],
        )

    def save_self(self, state: SelfState, persona_id: str = "default") -> None:
        """写入机器人自身状态（upsert）。"""
        if self._db is None:
            return
        self._db.execute(
            """
            INSERT INTO emotion_self
                (persona_id, base_libido, base_aggression,
                 current_libido, current_aggression, last_update)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(persona_id) DO UPDATE SET
                base_libido = excluded.base_libido,
                base_aggression = excluded.base_aggression,
                current_libido = excluded.current_libido,
                current_aggression = excluded.current_aggression,
                last_update = excluded.last_update
            """,
            (
                persona_id,
                state.base_libido,
                state.base_aggression,
                state.current_libido,
                state.current_aggression,
                state.last_update,
            ),
        )
        self._db.commit()

    # ------------------------------------------------------------------
    # 用户状态
    # ------------------------------------------------------------------

    def get_user(self, user_id: str, persona_id: str = "default") -> Optional[
        UserEmotionState
    ]:
        """读取某用户的情绪状态，不存在返回 None。"""
        if self._db is None:
            return None
        row = self._db.execute(
            "SELECT * FROM emotion_user WHERE user_id = ? AND persona_id = ?",
            (user_id, persona_id),
        ).fetchone()
        return _row_to_user(row) if row is not None else None

    def upsert_user(self, state: UserEmotionState) -> None:
        """写入某用户的情绪状态（upsert）。"""
        if self._db is None:
            return
        self._db.execute(
            """
            INSERT INTO emotion_user
                (user_id, persona_id, base_libido, base_aggression,
                 current_libido, current_aggression, affection, turn_count,
                 last_interaction, last_update, idle_triggered)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, persona_id) DO UPDATE SET
                base_libido = excluded.base_libido,
                base_aggression = excluded.base_aggression,
                current_libido = excluded.current_libido,
                current_aggression = excluded.current_aggression,
                affection = excluded.affection,
                turn_count = excluded.turn_count,
                last_interaction = excluded.last_interaction,
                last_update = excluded.last_update,
                idle_triggered = excluded.idle_triggered
            """,
            (
                state.user_id,
                state.persona_id,
                state.base_libido,
                state.base_aggression,
                state.current_libido,
                state.current_aggression,
                state.affection,
                state.turn_count,
                state.last_interaction,
                state.last_update,
                1 if state.idle_triggered else 0,
            ),
        )
        self._db.commit()

    def list_users(self, persona_id: str = "default") -> List[UserEmotionState]:
        """列出某 persona 下全部用户状态。"""
        if self._db is None:
            return []
        rows = self._db.execute(
            "SELECT * FROM emotion_user WHERE persona_id = ?",
            (persona_id,),
        ).fetchall()
        return [_row_to_user(r) for r in rows]

    def list_personas(self) -> List[str]:
        """列出所有存在情绪数据的 persona_id，用于周期衰减遍历。"""
        if self._db is None:
            return []
        rows = self._db.execute(
            "SELECT persona_id FROM emotion_user GROUP BY persona_id"
        ).fetchall()
        ids = {r["persona_id"] for r in rows}
        self_rows = self._db.execute(
            "SELECT persona_id FROM emotion_self GROUP BY persona_id"
        ).fetchall()
        ids |= {r["persona_id"] for r in self_rows}
        return sorted(ids) if ids else ["default"]

    def delete_user(self, user_id: str, persona_id: Optional[str] = None) -> int:
        """删除某用户的情绪状态。

        Args:
            user_id: 用户标识。
            persona_id: 指定 persona 时只删该人格；None 表示删全部人格。

        Returns:
            删除的行数。
        """
        if self._db is None:
            return 0
        if persona_id is None:
            cur = self._db.execute(
                "DELETE FROM emotion_user WHERE user_id = ?", (user_id,)
            )
        else:
            cur = self._db.execute(
                "DELETE FROM emotion_user WHERE user_id = ? AND persona_id = ?",
                (user_id, persona_id),
            )
        self._db.commit()
        return cur.rowcount or 0

    def migrate_alias_users(self, aliases: Dict[str, str]) -> int:
        """按身份映射把历史情绪行并入目标用户。

        配置语义是 ``{源用户ID: 目标用户ID}``。目标行不存在时直接把源行改名为
        目标；两行都存在时取 ``last_update`` 较新的情绪数值，合并轮次与时间戳。
        源行在删除前写入 ``emotion_user_alias_backup``，幂等且可人工回溯。

        Args:
            aliases: 已解析、归一化的用户别名映射。

        Returns:
            合并的源行数量。
        """
        if self._db is None or not aliases:
            return 0

        merged = 0
        try:
            for persona_id in self.list_personas():
                for source_id, target_id in aliases.items():
                    source_id = str(source_id).strip()
                    target_id = str(target_id).strip()
                    if not source_id or not target_id or source_id == target_id:
                        continue
                    source = self.get_user(source_id, persona_id)
                    if source is None:
                        continue

                    backup_row = source.to_dict()
                    self._db.execute(
                        """
                        INSERT INTO emotion_user_alias_backup
                            (source_user_id, target_user_id, persona_id,
                             state_json, merged_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            source_id,
                            target_id,
                            persona_id,
                            json.dumps(backup_row, ensure_ascii=False),
                            time.time(),
                        ),
                    )

                    target = self.get_user(target_id, persona_id)
                    if target is None:
                        self._db.execute(
                            """
                            UPDATE emotion_user
                            SET user_id = ?
                            WHERE user_id = ? AND persona_id = ?
                            """,
                            (target_id, source_id, persona_id),
                        )
                        merged += 1
                        continue

                    # 同一人的两份状态：数值以最近一次更新为准，累计轮次取并集。
                    newer = source if source.last_update > target.last_update else target
                    self._db.execute(
                        """
                        UPDATE emotion_user SET
                            base_libido = ?,
                            base_aggression = ?,
                            current_libido = ?,
                            current_aggression = ?,
                            affection = ?,
                            turn_count = ?,
                            last_interaction = ?,
                            last_update = ?,
                            idle_triggered = ?
                        WHERE user_id = ? AND persona_id = ?
                        """,
                        (
                            newer.base_libido,
                            newer.base_aggression,
                            newer.current_libido,
                            newer.current_aggression,
                            newer.affection,
                            int(source.turn_count) + int(target.turn_count),
                            max(source.last_interaction, target.last_interaction),
                            max(source.last_update, target.last_update),
                            1
                            if (source.idle_triggered or target.idle_triggered)
                            else 0,
                            target_id,
                            persona_id,
                        ),
                    )
                    self._db.execute(
                        "DELETE FROM emotion_user WHERE user_id = ? AND persona_id = ?",
                        (source_id, persona_id),
                    )
                    merged += 1

            if merged:
                self._db.commit()
                logger.info(f"情绪别名合并完成：{merged} 条情绪已并入目标用户")
        except Exception:
            self._db.rollback()
            raise
        return merged

    # ------------------------------------------------------------------
    # 一次性迁移元数据与备份
    # ------------------------------------------------------------------

    def get_meta(self, key: str) -> Optional[str]:
        """读取迁移元数据（不存在返回 None）。"""
        if self._db is None:
            return None
        row = self._db.execute(
            "SELECT value FROM emotion_meta WHERE key = ?", (key,)
        ).fetchone()
        return str(row["value"]) if row is not None else None

    def apply_favorability_merge(
        self,
        updates: list[Dict],
        marker_key: str,
        marker_value: str,
    ) -> int:
        """原子应用画像好感度批量合并，并写入旧值备份与完成标记。

        每项包含 user_id / persona_id / old_affection /
        profile_favorability / new_affection；只修改 affection 列。任何异常
        都会回滚整个事务（含备份与标记），可安全重试。
        """
        if self._db is None:
            return 0
        applied = 0
        try:
            now = time.time()
            for item in updates:
                user_id = str(item["user_id"])
                persona_id = str(item["persona_id"])
                cur = self._db.execute(
                    "UPDATE emotion_user SET affection = ? "
                    "WHERE user_id = ? AND persona_id = ?",
                    (item["new_affection"], user_id, persona_id),
                )
                if cur.rowcount:
                    self._db.execute(
                        "INSERT OR REPLACE INTO emotion_favorability_merge_backup "
                        "(user_id, persona_id, old_affection, profile_favorability, "
                        "new_affection, merged_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            user_id,
                            persona_id,
                            item["old_affection"],
                            item["profile_favorability"],
                            item["new_affection"],
                            now,
                        ),
                    )
                    applied += 1
            self._db.execute(
                "INSERT OR REPLACE INTO emotion_meta (key, value) VALUES (?, ?)",
                (marker_key, marker_value),
            )
            self._db.commit()
            return applied
        except Exception:
            self._db.rollback()
            raise

    def rollback_favorability_merge(
        self, marker_key: str, marker_value: str
    ) -> int:
        """按备份表恢复合并前的好感度。

        保留备份表与完成标记（标记改为 rolled_back 状态），避免下次启动
        自动合并又把回滚覆盖掉；恢复后若又发生新的情绪演化，再次回滚会
        写回最早的旧值，请按需手工处理。
        """
        if self._db is None:
            return 0
        try:
            rows = self._db.execute(
                "SELECT user_id, persona_id, old_affection "
                "FROM emotion_favorability_merge_backup"
            ).fetchall()
            restored = 0
            for row in rows:
                cur = self._db.execute(
                    "UPDATE emotion_user SET affection = ? "
                    "WHERE user_id = ? AND persona_id = ?",
                    (row["old_affection"], row["user_id"], row["persona_id"]),
                )
                restored += cur.rowcount or 0
            self._db.execute(
                "INSERT OR REPLACE INTO emotion_meta (key, value) VALUES (?, ?)",
                (marker_key, marker_value),
            )
            self._db.commit()
            return restored
        except Exception:
            self._db.rollback()
            raise


def _row_to_user(row: sqlite3.Row) -> UserEmotionState:
    """把数据库行转成数据模型。"""
    return UserEmotionState(
        user_id=row["user_id"],
        persona_id=row["persona_id"],
        base_libido=row["base_libido"],
        base_aggression=row["base_aggression"],
        current_libido=row["current_libido"],
        current_aggression=row["current_aggression"],
        affection=row["affection"],
        turn_count=row["turn_count"],
        last_interaction=row["last_interaction"],
        last_update=row["last_update"],
        idle_triggered=bool(row["idle_triggered"]),
    )
