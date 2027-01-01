"""画像历史好感度 0.7/0.3 批量合并迁移的测试。"""

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from astrbot_plugin_cerebra.cerebra.emotion.component import EmotionComponent
from astrbot_plugin_cerebra.cerebra.emotion.favorability_merge import (
    FAVORABILITY_MERGE_MARKER,
    merge_profile_favorability_once,
    rollback_marker_value,
)
from astrbot_plugin_cerebra.cerebra.emotion.models import UserEmotionState
from astrbot_plugin_cerebra.cerebra.emotion.storage import EmotionStorage


def _storage(tmp_path) -> EmotionStorage:
    storage = EmotionStorage(tmp_path / "emotion.db")
    storage.init_schema()
    return storage


def _state(user_id: str, affection: float, persona_id: str = "default") -> UserEmotionState:
    return UserEmotionState(
        user_id=user_id,
        persona_id=persona_id,
        base_libido=25.0,
        base_aggression=25.0,
        current_libido=25.0,
        current_aggression=25.0,
        affection=affection,
        turn_count=3,
        last_interaction=100.0,
        last_update=100.0,
    )


class FakeProfileStorage:
    is_available = True

    def __init__(self, personas, profiles):
        # profiles: {(persona_id, user_id, group_id): favorability}
        self.personas = personas
        self.profiles = profiles

    async def list_known_personas(self):
        return list(self.personas)

    async def list_all_users(self, persona_id="default"):
        result = []
        for (p, user_id, group_id), value in self.profiles.items():
            if p == persona_id and value is not None:
                result.append({"user_id": user_id, "group_id": group_id})
        return result

    async def get_user_profile(self, user_id, group_id="default", persona_id="default"):
        key = (persona_id, user_id, group_id)
        if key not in self.profiles:
            return None
        value = self.profiles[key]
        if value is None:
            return None
        return SimpleNamespace(favorability=value)


@pytest.mark.asyncio
async def test_merge_weights_only_positive_profile_with_existing_emotion(tmp_path):
    storage = _storage(tmp_path)
    storage.upsert_user(_state("u1", 53.342))
    storage.upsert_user(_state("u2", 60.0))
    storage.upsert_user(_state("u4", 50.0))
    profile = FakeProfileStorage(
        personas=["default"],
        profiles={
            ("default", "u1", "default"): 86.0,   # 情绪已有 + 画像有值 -> 合并
            ("default", "u2", "default"): 0.0,    # 画像 0 -> 跳过
            ("default", "u3", "default"): 40.0,   # 情绪无记录 -> 跳过
            ("default", "u4", "default"): 30.0,   # 合并 50*0.7+30*0.3=44
        },
    )

    result = await merge_profile_favorability_once(
        profile, storage, data_dir=tmp_path, owned_by_emotion=True
    )

    assert result["applied"] == 2
    assert result["considered"] == 2
    assert storage.get_user("u1").affection == 63.14
    assert storage.get_user("u2").affection == 60.0
    assert storage.get_user("u3") is None
    assert storage.get_user("u4").affection == 44.0
    # 只改好感度，其他状态保持不变
    assert storage.get_user("u1").turn_count == 3
    assert storage.get_user("u1").current_libido == 25.0

    backup_files = list((tmp_path / "emotion").glob("favorability_merge_backup_*.json"))
    assert len(backup_files) == 1
    payload = json.loads(backup_files[0].read_text(encoding="utf-8"))
    assert payload["weights"] == {"emotion": 0.7, "profile": 0.3}
    by_user = {item["user_id"]: item for item in payload["entries"]}
    assert by_user["u1"]["old_affection"] == 53.342
    assert by_user["u1"]["profile_favorability"] == 86.0
    assert by_user["u1"]["new_affection"] == 63.14
    assert set(by_user) == {"u1", "u4"}

    backup_rows = storage._db.execute(
        "SELECT user_id, old_affection, new_affection FROM emotion_favorability_merge_backup "
        "ORDER BY user_id"
    ).fetchall()
    assert [(r["user_id"], r["old_affection"], r["new_affection"]) for r in backup_rows] == [
        ("u1", 53.342, 63.14),
        ("u4", 50.0, 44.0),
    ]
    assert storage.get_meta(FAVORABILITY_MERGE_MARKER) is not None
    storage.close()


@pytest.mark.asyncio
async def test_merge_is_idempotent_and_rollback_blocks_rerun(tmp_path):
    storage = _storage(tmp_path)
    storage.upsert_user(_state("u1", 53.342))
    profile = FakeProfileStorage(
        personas=["default"],
        profiles={("default", "u1", "default"): 86.0},
    )

    first = await merge_profile_favorability_once(
        profile, storage, data_dir=tmp_path, owned_by_emotion=True
    )
    assert first["applied"] == 1
    assert storage.get_user("u1").affection == 63.14

    second = await merge_profile_favorability_once(
        profile, storage, data_dir=tmp_path, owned_by_emotion=True
    )
    assert second["skipped"] == "already_done"
    assert second["applied"] == 0
    assert storage.get_user("u1").affection == 63.14

    restored = storage.rollback_favorability_merge(
        FAVORABILITY_MERGE_MARKER, rollback_marker_value()
    )
    assert restored == 1
    assert storage.get_user("u1").affection == 53.342
    assert "rolled_back" in storage.get_meta(FAVORABILITY_MERGE_MARKER)

    third = await merge_profile_favorability_once(
        profile, storage, data_dir=tmp_path, owned_by_emotion=True
    )
    assert third["skipped"] == "already_done"
    assert storage.get_user("u1").affection == 53.342
    storage.close()


@pytest.mark.asyncio
async def test_merge_prefers_default_group_then_max(tmp_path):
    storage = _storage(tmp_path)
    storage.upsert_user(_state("u1", 50.0))
    storage.upsert_user(_state("u2", 50.0))
    profile = FakeProfileStorage(
        personas=["default"],
        profiles={
            ("default", "u1", "default"): 20.0,
            ("default", "u1", "group_a"): 80.0,  # 优先 default=20
            ("default", "u2", "group_a"): 80.0,
            ("default", "u2", "group_b"): 40.0,  # 无 default -> 取最大 80
        },
    )
    result = await merge_profile_favorability_once(
        profile, storage, data_dir=tmp_path, owned_by_emotion=True
    )
    assert result["applied"] == 2
    assert storage.get_user("u1").affection == 41.0  # 50*0.7 + 20*0.3
    assert storage.get_user("u2").affection == 59.0  # 50*0.7 + 80*0.3
    storage.close()


@pytest.mark.asyncio
async def test_merge_respects_ownership_switch(tmp_path):
    storage = _storage(tmp_path)
    storage.upsert_user(_state("u1", 50.0))
    profile = FakeProfileStorage(
        personas=["default"],
        profiles={("default", "u1", "default"): 86.0},
    )
    result = await merge_profile_favorability_once(
        profile, storage, data_dir=tmp_path, owned_by_emotion=False
    )
    assert result["skipped"] == "ownership_disabled"
    assert storage.get_user("u1").affection == 50.0
    assert storage.get_meta(FAVORABILITY_MERGE_MARKER) is None
    storage.close()


@pytest.mark.asyncio
async def test_apply_is_atomic_on_failure(tmp_path):
    storage = _storage(tmp_path)
    storage.upsert_user(_state("u1", 50.0))
    storage.upsert_user(_state("u2", 50.0))
    storage._db.execute(
        "CREATE TRIGGER fail_backup BEFORE INSERT ON emotion_favorability_merge_backup "
        "WHEN NEW.user_id = 'u2' BEGIN SELECT RAISE(ABORT, 'boom'); END;"
    )
    storage._db.commit()
    updates = [
        {"user_id": "u1", "persona_id": "default", "old_affection": 50.0,
         "profile_favorability": 80.0, "new_affection": 59.0},
        {"user_id": "u2", "persona_id": "default", "old_affection": 50.0,
         "profile_favorability": 80.0, "new_affection": 59.0},
    ]
    with pytest.raises(sqlite3.IntegrityError):
        storage.apply_favorability_merge(updates, FAVORABILITY_MERGE_MARKER, "done")
    assert storage.get_user("u1").affection == 50.0
    assert storage.get_user("u2").affection == 50.0
    assert storage.get_meta(FAVORABILITY_MERGE_MARKER) is None
    assert storage._db.execute(
        "SELECT COUNT(*) FROM emotion_favorability_merge_backup"
    ).fetchone()[0] == 0
    storage.close()


@pytest.mark.asyncio
async def test_component_initialize_runs_merge_once(tmp_path, monkeypatch):
    emotion_dir = tmp_path / "emotion"
    emotion_dir.mkdir(parents=True)
    seed = EmotionStorage(emotion_dir / "emotion.db")
    seed.init_schema()
    seed.upsert_user(_state("u1", 53.342))
    seed.close()

    class FakeConfig:
        data_dir = tmp_path

        def get(self, key, default=None):
            values = {
                "emotion.enable": True,
                "emotion.inject": True,
                "emotion.initial_drive": 25,
                "emotion.initial_affection": 50,
                "emotion.sensitivity": 30,
                "emotion.decay_hours": 2.0,
                "emotion.lock_turns": 5,
                "profile.favorability_owned_by_emotion": True,
                "identity.user_id_aliases": "",
            }
            return values.get(key, default)

    fake_config = FakeConfig()
    profile = FakeProfileStorage(
        personas=["default"],
        profiles={("default", "u1", "default"): 86.0},
    )

    class FakeManager:
        def get_component(self, name, type_=None):
            return profile if name == "profile" else None

    monkeypatch.setattr(
        "astrbot_plugin_cerebra.cerebra.config.get_config", lambda: fake_config
    )
    monkeypatch.setattr(
        "astrbot_plugin_cerebra.cerebra.core.get_component_manager",
        lambda: FakeManager(),
    )

    component = EmotionComponent()
    await component.initialize()
    try:
        assert component.get_recorded_user_state("u1").affection == 63.14
    finally:
        await component.shutdown()
