"""情绪中枢好感度统一写入与画像历史值迁移的行为测试。"""

from types import SimpleNamespace

import pytest

from astrbot_plugin_cerebra.cerebra.emotion.component import EmotionComponent
from astrbot_plugin_cerebra.cerebra.emotion.storage import EmotionStorage


def _component(tmp_path) -> EmotionComponent:
    storage = EmotionStorage(tmp_path / "emotion.db")
    storage.init_schema()
    component = EmotionComponent()
    component._storage = storage
    component._is_available = True
    return component


@pytest.mark.asyncio
async def test_set_affection_writes_single_source_and_clamps(tmp_path):
    component = _component(tmp_path)
    assert component.get_recorded_user_state("u1") is None

    assert component.set_affection("u1", 73.5) is True
    recorded = component.get_recorded_user_state("u1")
    assert recorded is not None
    assert recorded.affection == 73.5

    assert component.set_affection("u1", 150) is True
    assert component.get_recorded_user_state("u1").affection == 100.0
    assert component.set_affection("u1", -5) is True
    assert component.get_recorded_user_state("u1").affection == 0.0
    assert component.set_affection("u1", "not-a-number") is False
    component._storage.close()


@pytest.mark.asyncio
async def test_first_turn_seeds_and_persists_profile_favorability(tmp_path, monkeypatch):
    """老用户首次对话时，画像 favorability 必须真正迁入 emotion.db。"""
    component = _component(tmp_path)

    profile = SimpleNamespace(favorability=86.0)

    class FakeProfileStorage:
        is_available = True

        async def get_or_create(self, user_id, group_id="", persona_id="default"):
            return profile

    class FakeManager:
        def get_component(self, name, type_=None):
            if name == "profile":
                return FakeProfileStorage()
            return None

    monkeypatch.setattr(
        "astrbot_plugin_cerebra.cerebra.config.get_config",
        lambda: SimpleNamespace(
            get=lambda key, default=None: True
            if key == "profile.favorability_owned_by_emotion"
            else default
        ),
    )
    monkeypatch.setattr(
        "astrbot_plugin_cerebra.cerebra.core.get_component_manager",
        lambda: FakeManager(),
    )

    await component.record_turn("u1", "default", "你好", "")

    recorded = component.get_recorded_user_state("u1")
    assert recorded is not None
    assert recorded.affection == 86.0
    assert recorded.turn_count == 1
    component._storage.close()


@pytest.mark.asyncio
async def test_seed_skipped_when_ownership_disabled(tmp_path, monkeypatch):
    component = _component(tmp_path)

    class FakeProfileStorage:
        is_available = True

        async def get_or_create(self, *args, **kwargs):
            return SimpleNamespace(favorability=86.0)

    class FakeManager:
        def get_component(self, name, type_=None):
            return FakeProfileStorage() if name == "profile" else None

    monkeypatch.setattr(
        "astrbot_plugin_cerebra.cerebra.config.get_config",
        lambda: SimpleNamespace(get=lambda key, default=None: False),
    )
    monkeypatch.setattr(
        "astrbot_plugin_cerebra.cerebra.core.get_component_manager",
        lambda: FakeManager(),
    )

    await component.record_turn("u1", "default", "你好", "")
    recorded = component.get_recorded_user_state("u1")
    assert recorded is not None
    assert recorded.affection == 50.0
    component._storage.close()
