#!/usr/bin/env python3
"""插件标识符改名后的数据目录迁移。

背景
----
插件标识符（metadata.yaml 的 ``name``）决定数据目录：

    data/plugin_data/<name>/

从 ``astrbot_plugin_iris_memory`` 改为 ``astrbot_plugin_iris_brain`` 后，
宿主会去读一个空目录，表现为「所有记忆、画像、情绪数据都不见了」——
实际数据还在旧目录里，只是插件读不到。

本脚本把旧目录整体迁移到新目录，并做校验。

用法
----
先停插件（面板 → 插件 → 大脑 → 停用），然后：

    # 预演，只看会做什么，不动文件
    python3 migrate_plugin_data.py --data-root /AstrBot/data/plugin_data --dry-run

    # 实际迁移
    python3 migrate_plugin_data.py --data-root /AstrBot/data/plugin_data

    # 如果迁移后想回滚
    python3 migrate_plugin_data.py --data-root /AstrBot/data/plugin_data --rollback

默认是**复制**而不是移动：迁移后旧目录仍在，确认新版本跑通后再手工删除。
加 ``--move`` 改为移动（更快，但回滚需要反向操作）。

为什么不用 mv
-------------
复制能保留旧目录作为即时回滚点。SQLite 库在复制时需要一致性快照，
本脚本对 ``.db`` 文件用 SQLite backup API，避免复制到写了一半的库。
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from pathlib import Path

OLD_NAME = "astrbot_plugin_iris_memory"
NEW_NAME = "astrbot_plugin_iris_brain"


def copy_sqlite(src: Path, dst: Path) -> None:
    """用 SQLite backup API 做一致性快照（含 WAL 中未落盘的数据）。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    src_conn = sqlite3.connect(str(src), timeout=15)
    try:
        dst_conn = sqlite3.connect(str(dst), timeout=15)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


def copy_tree(src: Path, dst: Path) -> tuple[int, int]:
    """复制目录树，SQLite 文件走 backup API。

    Returns:
        (普通文件数, SQLite 文件数)
    """
    plain = 0
    dbs = 0
    for item in src.rglob("*"):
        if not item.is_file():
            continue
        rel = item.relative_to(src)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if item.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
            try:
                copy_sqlite(item, target)
                dbs += 1
                continue
            except Exception as exc:  # 不是合法 SQLite 就退回普通复制
                print(f"  [warn] {rel} 无法用 backup API 复制（{exc}），改用普通复制")
        shutil.copy2(item, target)
        plain += 1
    return plain, dbs


def dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def count_files(path: Path) -> int:
    return sum(1 for f in path.rglob("*") if f.is_file())


def do_migrate(data_root: Path, dry_run: bool, move: bool) -> int:
    old = data_root / OLD_NAME
    new = data_root / NEW_NAME

    print(f"数据根目录: {data_root}")
    print(f"  旧: {old}")
    print(f"  新: {new}")
    print()

    if not old.is_dir():
        print(f"[错误] 旧目录不存在：{old}")
        print("       如果已经迁移过，用 --rollback 反向操作。")
        return 1

    if new.exists() and any(new.iterdir()):
        print(f"[错误] 新目录已存在且非空：{new}")
        print("       为避免覆盖已有数据，本脚本不做合并。")
        print("       确认要重来请先手工移走新目录。")
        return 1

    files = count_files(old)
    size = dir_size(old)
    print(f"待迁移：{files} 个文件，{size / 1024 / 1024:.2f} MB")

    if dry_run:
        print()
        print("[预演] 未改动任何文件。去掉 --dry-run 执行实际迁移。")
        return 0

    print()
    if move:
        print("模式：移动")
        if new.exists():
            shutil.rmtree(new)
        shutil.move(str(old), str(new))
        plain, dbs = count_files(new), 0
    else:
        print("模式：复制（旧目录保留作回滚点）")
        plain, dbs = copy_tree(old, new)
        print(f"  已复制：普通文件 {plain}，SQLite {dbs}")

    # 校验
    new_files = count_files(new)
    new_size = dir_size(new)
    print()
    print("=== 校验 ===")
    print(f"  文件数：旧 {files} → 新 {new_files}  {'OK' if new_files == files else '不一致！'}")
    print(f"  大小：  {size / 1024 / 1024:.2f} MB → {new_size / 1024 / 1024:.2f} MB")

    if new_files != files:
        print()
        print("[警告] 文件数不一致，请检查后再启动插件。")
        return 2

    print()
    print("[完成] 现在可以启动插件了。")
    if not move:
        print()
        print(f"确认新版本跑通后，可删除旧目录释放空间：")
        print(f"  rm -rf {old}")
        print("回滚：")
        print(f"  python3 {Path(__file__).name} --data-root {data_root} --rollback")
    return 0


def do_rollback(data_root: Path) -> int:
    old = data_root / OLD_NAME
    new = data_root / NEW_NAME

    print(f"回滚：{new} → {old}")
    if not new.is_dir():
        print(f"[错误] 新目录不存在：{new}")
        return 1
    if old.exists() and any(old.iterdir()):
        print(f"[提示] 旧目录已存在且非空，将覆盖其中内容")
        shutil.rmtree(old)

    plain, dbs = copy_tree(new, old)
    print(f"  已恢复：普通文件 {plain}，SQLite {dbs}")
    print()
    print("[完成] 回滚成功。注意：这会把插件标识符改回旧名的版本才能读到数据。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="插件标识符改名后的数据目录迁移",
    )
    parser.add_argument(
        "--data-root",
        default="/AstrBot/data/plugin_data",
        help="plugin_data 目录（默认 /AstrBot/data/plugin_data）",
    )
    parser.add_argument("--dry-run", action="store_true", help="只预演，不动文件")
    parser.add_argument("--move", action="store_true", help="移动而非复制（不保留回滚点）")
    parser.add_argument("--rollback", action="store_true", help="从新目录回滚到旧目录")
    args = parser.parse_args()

    data_root = Path(args.data_root)
    if not data_root.is_dir():
        print(f"[错误] 数据根目录不存在：{data_root}")
        return 1

    if args.rollback:
        return do_rollback(data_root)
    return do_migrate(data_root, args.dry_run, args.move)


if __name__ == "__main__":
    sys.exit(main())
