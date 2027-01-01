"""画像页好感度与情绪中枢统一读写的路由测试。"""

import pytest
from quart import Quart

from astrbot_plugin_cerebra.cerebra.emotion.component import EmotionComponent
from astrbot_plugin_cerebra.cerebra.emotion.storage import EmotionStorage
from astrbot_plugin_cerebra.cerebra.profile.models import UserProfile
from astrbot_plugin_cerebra.cerebra.web.routes import profile as profile_routes


class FakeWebContext:
    def __init__(self):
        self.routes = []

    def register_web_api(self, route, handler, methods, desc):
        self.routes.append((route, handler, methods, desc))


class FakeManager:
    def __init__(self, components):
        self.components = components

    def get_component(self, name, type_=None):
        return self.components.get(name)


class FakeProfileStorage:
    is_available = True

    def __init__(self, profile):
        self.profile = profile
        self.updated = None

    async def get_user_profile(self, user_id, group_id=None, persona_id="default"):
        if self.profile and self.profile.user_id == user_id:
            return self.profile
        return None

    async def update_user_profile(self, user_id, group_id, updates, persona_id="default"):
        self.updated = {
            "user_id": user_id,
            "group_id": group_id,
            "updates": dict(updates),
            "persona_id": persona_id,
        }
        if self.profile and "favorability" in updates:
            self.profile.favorability = float(updates["favorability"])
        return True


def _emotion(tmp_path, affection: float | None = None) -> EmotionComponent:
    storage = EmotionStorage(tmp_path / "emotion.db")
    storage.init_schema()
    component = EmotionComponent()
    component._storage = storage
    component._is_available = True
    if affection is not None:
        assert component.set_affection("u1", affection)
    return component


def _app(profile_storage, emotion, monkeypatch, *, owned_by_emotion=True):
    manager = FakeManager({"profile": profile_storage, "emotion": emotion})
    monkeypatch.setattr(profile_routes, "get_component_manager", lambda: manager)
    monkeypatch.setattr(
        profile_routes,
        "get_config",
        lambda: type(
            "Cfg",
            (),
            {"get": lambda self, key, default=None: owned_by_emotion
             if key == "profile.favorability_owned_by_emotion" else default},
        )(),
    )
    context = FakeWebContext()
    profile_routes.register_profile_routes(context)
    app = Quart("test_profile_favorability")
    for index, (route, handler, methods, _desc) in enumerate(context.routes):
        app.add_url_rule(route, f"profile_{index}", handler, methods=methods)
    return app


@pytest.mark.asyncio
async def test_profile_get_uses_emotion_affection_when_owned(tmp_path, monkeypatch):
    profile_storage = FakeProfileStorage(
        UserProfile(user_id="u1", user_name="Bbzv0186adb", favorability=0.0)
    )
    emotion = _emotion(tmp_path, 55.6)
    app = _app(profile_storage, emotion, monkeypatch)

    response = await app.test_client().get(
        "/astrbot_plugin_cerebra/profile/user?user_id=u1&group_id=default"
    )
    payload = await response.get_json()

    assert response.status_code == 200
    assert payload["profile"]["favorability"] == 55.6
    assert payload["profile"]["favorability_source"] == "emotion"
    # 返回覆盖不应修改画像存储中的历史值
    assert profile_storage.profile.favorability == 0.0
    emotion._storage.close()


@pytest.mark.asyncio
async def test_profile_update_favorability_writes_emotion_single_source(tmp_path, monkeypatch):
    profile_storage = FakeProfileStorage(
        UserProfile(user_id="u1", user_name="Bbzv0186adb", favorability=0.0)
    )
    emotion = _emotion(tmp_path, 55.6)
    app = _app(profile_storage, emotion, monkeypatch)
    client = app.test_client()

    response = await client.post(
        "/astrbot_plugin_cerebra/profile/user/update",
        json={"user_id": "u1", "favorability": 88},
    )
    payload = await response.get_json()

    assert response.status_code == 200
    assert payload["success"] is True
    assert emotion.get_recorded_user_state("u1").affection == 88.0
    assert profile_storage.updated["updates"]["favorability"] == 88

    # 重新读取画像页时展示情绪中枢的新值
    response = await client.get(
        "/astrbot_plugin_cerebra/profile/user?user_id=u1&group_id=default"
    )
    payload = await response.get_json()
    assert payload["profile"]["favorability"] == 88.0
    assert payload["profile"]["favorability_source"] == "emotion"
    emotion._storage.close()


@pytest.mark.asyncio
async def test_profile_update_rejects_out_of_range_favorability(tmp_path, monkeypatch):
    profile_storage = FakeProfileStorage(UserProfile(user_id="u1", favorability=0.0))
    emotion = _emotion(tmp_path, 55.6)
    app = _app(profile_storage, emotion, monkeypatch)

    response = await app.test_client().post(
        "/astrbot_plugin_cerebra/profile/user/update",
        json={"user_id": "u1", "favorability": 150},
    )
    assert response.status_code == 400
    assert emotion.get_recorded_user_state("u1").affection == 55.6
    assert profile_storage.updated is None
    emotion._storage.close()


@pytest.mark.asyncio
async def test_profile_falls_back_when_ownership_disabled(tmp_path, monkeypatch):
    profile_storage = FakeProfileStorage(
        UserProfile(user_id="u1", favorability=30.0)
    )
    emotion = _emotion(tmp_path, 55.6)
    app = _app(profile_storage, emotion, monkeypatch, owned_by_emotion=False)
    client = app.test_client()

    response = await client.get(
        "/astrbot_plugin_cerebra/profile/user?user_id=u1&group_id=default"
    )
    payload = await response.get_json()
    assert payload["profile"]["favorability"] == 30.0
    assert payload["profile"]["favorability_source"] == "profile"

    # 归属开关关闭时保持旧行为：只更新画像字段，不改情绪中枢
    response = await client.post(
        "/astrbot_plugin_cerebra/profile/user/update",
        json={"user_id": "u1", "favorability": 70},
    )
    assert response.status_code == 200
    assert profile_storage.updated["updates"]["favorability"] == 70
    assert emotion.get_recorded_user_state("u1").affection == 55.6
    emotion._storage.close()


@pytest.mark.asyncio
async def test_profile_falls_back_to_profile_value_without_emotion_record(tmp_path, monkeypatch):
    profile_storage = FakeProfileStorage(
        UserProfile(user_id="u1", favorability=42.0)
    )
    emotion = _emotion(tmp_path)
    app = _app(profile_storage, emotion, monkeypatch)

    response = await app.test_client().get(
        "/astrbot_plugin_cerebra/profile/user?user_id=u1&group_id=default"
    )
    payload = await response.get_json()
    assert payload["profile"]["favorability"] == 42.0
    assert payload["profile"]["favorability_source"] == "profile"
    emotion._storage.close()
