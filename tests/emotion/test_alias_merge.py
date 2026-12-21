"""情绪别名合并：历史源用户行并入目标用户。"""

from astrbot_plugin_cerebra.cerebra.emotion.models import UserEmotionState
from astrbot_plugin_cerebra.cerebra.emotion.storage import EmotionStorage


def _state(user_id: str, *, persona_id: str = "default", **overrides) -> UserEmotionState:
    values = dict(
        user_id=user_id,
        persona_id=persona_id,
        base_libido=25.0,
        base_aggression=25.0,
        current_libido=25.0,
        current_aggression=25.0,
        affection=50.0,
        turn_count=0,
        last_interaction=0.0,
        last_update=0.0,
    )
    values.update(overrides)
    return UserEmotionState(**values)


def _storage(tmp_path) -> EmotionStorage:
    storage = EmotionStorage(tmp_path / "emotion.db")
    storage.init_schema()
    return storage


def test_alias_merge_keeps_newer_target_state_and_sums_turns(tmp_path):
    storage = _storage(tmp_path)
    storage.upsert_user(
        _state(
            "web_login",
            base_libido=11,
            current_libido=13,
            affection=40,
            turn_count=2,
            last_interaction=100,
            last_update=100,
            idle_triggered=True,
        )
    )
    storage.upsert_user(
        _state(
            "8495766039",
            base_libido=21,
            current_libido=23,
            affection=60,
            turn_count=7,
            last_interaction=200,
            last_update=200,
        )
    )

    assert storage.migrate_alias_users({"web_login": "8495766039"}) == 1

    target = storage.get_user("8495766039")
    assert target is not None
    assert target.turn_count == 9
    assert target.affection == 60
    assert target.base_libido == 21
    assert target.current_libido == 23
    assert target.last_interaction == 200
    assert target.last_update == 200
    assert target.idle_triggered is True
    assert storage.get_user("web_login") is None

    backup = storage._db.execute(
        "SELECT source_user_id, target_user_id FROM emotion_user_alias_backup"
    ).fetchall()
    assert [(row[0], row[1]) for row in backup] == [("web_login", "8495766039")]
    storage.close()


def test_alias_merge_prefers_newer_source_state(tmp_path):
    storage = _storage(tmp_path)
    storage.upsert_user(_state("old", affection=30, turn_count=1, last_update=50))
    storage.upsert_user(
        _state("new", affection=70, turn_count=4, current_libido=33, last_update=500)
    )

    assert storage.migrate_alias_users({"old": "new"}) == 1

    target = storage.get_user("new")
    assert target is not None
    assert target.affection == 70
    assert target.current_libido == 33
    assert target.turn_count == 5
    assert target.last_update == 500
    storage.close()


def test_alias_merge_renames_when_target_missing_and_is_idempotent(tmp_path):
    storage = _storage(tmp_path)
    storage.upsert_user(_state("only_source", affection=44, turn_count=3, last_update=33))

    assert storage.migrate_alias_users({"only_source": "target"}) == 1
    target = storage.get_user("target")
    assert target is not None
    assert target.affection == 44
    assert target.turn_count == 3
    assert target.last_update == 33
    assert storage.get_user("only_source") is None

    # 第二次运行没有源行可合并，不应重复累计轮次或产生新备份。
    assert storage.migrate_alias_users({"only_source": "target"}) == 0
    assert storage.get_user("target").turn_count == 3
    backups = storage._db.execute(
        "SELECT COUNT(*) FROM emotion_user_alias_backup"
    ).fetchone()[0]
    assert backups == 1
    storage.close()
