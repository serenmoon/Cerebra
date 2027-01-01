#!/usr/bin/env python3
"""回滚「画像→情绪中枢」历史好感度 0.7/0.3 批量合并。

背景
----
插件启动时会在情绪中枢执行一次 ``favorability_merge_v1`` 批量合并，
修改 ``emotion.db`` 中已有情绪记录的 ``affection``。合并前会把每一行旧值
写入 ``emotion_favorability_merge_backup`` 表，并生成一份 JSON 备份：
``<data_dir>/emotion/favorability_merge_backup_<ns>.json``。

如果合并结果不符合预期，可先停用插件，再用本脚本按备份表恢复旧值。
脚本会把完成标记改为 rolled_back，避免下次启动自动合并又把回滚覆盖。

用法
----
    # 预演（只显示将恢复多少条，不写库）
    python scripts/rollback_favorability_merge.py \
        --emotion-db /AstrBot/data/plugin_data/astrbot_plugin_cerebra/emotion/emotion.db --dry-run

    # 实际回滚
    python scripts/rollback_favorability_merge.py \
        --emotion-db /AstrBot/data/plugin_data/astrbot_plugin_cerebra/emotion/emotion.db

注意：回滚会覆盖合并之后该用户的好感度变化（恢复为合并前的 old_affection）；
若合并后又发生了新的对话演化，请谨慎评估后再执行。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

MARKER_KEY = "favorability_merge_v1"


def _rolled_back_marker() -> str:
    return json.dumps(
        {
            "status": "rolled_back",
            "count": 0,
            "emotion_weight": 0.7,
            "profile_weight": 0.3,
            "at": time.time(),
            "at_iso": datetime.now().isoformat(),
        },
        ensure_ascii=False,
    )


def rollback(db_path: Path, dry_run: bool) -> int:
    if not db_path.is_file():
        print(f"[错误] 找不到情绪数据库：{db_path}", file=sys.stderr)
        return 1
    conn = sqlite3.connect(str(db_path), timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        if "emotion_favorability_merge_backup" not in tables:
            print("[提示] 数据库中没有好感度合并备份表，无需回滚。")
            return 0
        rows = conn.execute(
            "SELECT user_id, persona_id, old_affection, new_affection "
            "FROM emotion_favorability_merge_backup ORDER BY user_id, persona_id"
        ).fetchall()
        if not rows:
            print("[提示] 备份表为空，无需回滚。")
            return 0
        print(f"找到 {len(rows)} 条合并备份：")
        for row in rows[:20]:
            print(
                f"  {row['user_id']} @ {row['persona_id']}: "
                f"{row['new_affection']} -> {row['old_affection']}"
            )
        if len(rows) > 20:
            print(f"  ... 其余 {len(rows) - 20} 条省略")
        if dry_run:
            print("[预演] 未改动数据库。去掉 --dry-run 执行实际回滚。")
            return 0
        with conn:
            restored = 0
            for row in rows:
                cur = conn.execute(
                    "UPDATE emotion_user SET affection = ? "
                    "WHERE user_id = ? AND persona_id = ?",
                    (row["old_affection"], row["user_id"], row["persona_id"]),
                )
                restored += cur.rowcount or 0
            conn.execute(
                "CREATE TABLE IF NOT EXISTS emotion_meta ("
                "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT OR REPLACE INTO emotion_meta (key, value) VALUES (?, ?)",
                (MARKER_KEY, _rolled_back_marker()),
            )
        print(f"[完成] 已恢复 {restored} 条情绪好感度，标记为 rolled_back。")
        return 0
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emotion-db", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    return rollback(args.emotion_db, args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
