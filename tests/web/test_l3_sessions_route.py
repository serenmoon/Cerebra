"""L3 图谱会话范围路由测试（群聊 + 私聊）。"""

import sqlite3
from types import SimpleNamespace

import pytest
from quart import Quart

from astrbot_plugin_cerebra.cerebra.l3_kg.adapter import L3KGAdapter
from astrbot_plugin_cerebra.cerebra.l3_kg.models import GraphNode
from astrbot_plugin_cerebra.cerebra.web.routes import memory as memory_routes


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

    def __init__(self, groups, users):
        self.groups = groups
        self.users = users

    async def list_groups(self, persona_id="default"):
        return list(self.groups)

    async def get_user_profile(self, user_id, group_id="default", persona_id="default"):
        return self.users.get(user_id)


def _adapter() -> L3KGAdapter:
    adapter = L3KGAdapter()
    adapter._db = sqlite3.connect(":memory:", check_same_thread=False)
    adapter._db.row_factory = sqlite3.Row
    adapter._db.execute("PRAGMA foreign_keys=ON")
    adapter._create_schema_unlocked()
    adapter._is_available = True
    return adapter


async def _add_node(adapter, *, name, group_id="", properties=None):
    node = GraphNode(
        id="",
        label="Person",
        name=name,
        content=name,
        confidence=0.9,
        group_id=group_id,
        properties=dict(properties or {}),
    )
    node.id = node.generate_id()
    assert await adapter.add_node(node)
    return node.id


def _make_app(manager, monkeypatch):
    monkeypatch.setattr(
        memory_routes, "get_component_manager", lambda: manager
    )
    context = FakeWebContext()
    memory_routes.register_memory_routes(context)
    app = Quart("test_l3_sessions")
    for index, (route, handler, methods, _desc) in enumerate(context.routes):
        app.add_url_rule(route, f"memory_{index}", handler, methods=methods)
    return app


@pytest.mark.asyncio
async def test_list_l3_sessions_includes_groups_and_private_chats(monkeypatch):
    adapter = _adapter()
    await _add_node(adapter, name="group_member", group_id="group_1")
    await _add_node(
        adapter, name="private_u1", group_id="", properties={"active_users": "u1,u2"}
    )
    await _add_node(
        adapter, name="private_u2", group_id="", properties={"user_id": "u2"}
    )
    profile = FakeProfileStorage(
        groups=[
            {"group_id": "group_1", "group_name": "一群"},
            {"group_id": "group_empty", "group_name": "空群"},
        ],
        users={"u1": SimpleNamespace(user_name="小一")},
    )
    manager = FakeManager({"l3_kg": adapter, "profile": profile, "l1_buffer": None})
    app = _make_app(manager, monkeypatch)

    response = await app.test_client().get("/astrbot_plugin_cerebra/memory/l3/sessions")
    payload = await response.get_json()

    assert response.status_code == 200
    assert payload["success"] is True
    by_id = {item["session_id"]: item for item in payload["sessions"]}
    assert by_id["group_1"]["session_type"] == "group"
    assert by_id["group_1"]["title"] == "一群"
    # 画像中存在但图谱暂无节点的群聊仍保留（与原群聊下拉行为一致）
    assert by_id["group_empty"]["title"] == "空群"
    assert by_id["private:u1"]["session_type"] == "private"
    assert by_id["private:u1"]["user_id"] == "u1"
    assert by_id["private:u1"]["title"] == "私聊 · 小一"
    assert by_id["private:u2"]["title"] == "私聊 · u2"
    # 群聊在前，私聊在后
    ids = [item["session_id"] for item in payload["sessions"]]
    assert ids == ["group_1", "group_empty", "private:u1", "private:u2"]


@pytest.mark.asyncio
async def test_list_l3_sessions_returns_503_when_l3_unavailable(monkeypatch):
    manager = FakeManager({"l3_kg": None})
    app = _make_app(manager, monkeypatch)
    response = await app.test_client().get("/astrbot_plugin_cerebra/memory/l3/sessions")
    assert response.status_code == 503
    payload = await response.get_json()
    assert payload["success"] is False


@pytest.mark.asyncio
async def test_get_l3_graph_passes_session_scope_to_random_and_expand(monkeypatch):
    calls = {}

    class FakeAdapter:
        is_available = True

        async def get_random_person_node(self, group_id=None):
            calls["random_scope"] = group_id
            return {
                "id": "person_u1",
                "label": "Person",
                "name": "u1",
                "content": "用户 u1",
                "confidence": 0.9,
            }

        async def expand_from_node(self, **kwargs):
            calls["expand"] = kwargs
            return [], []

    manager = FakeManager({"l3_kg": FakeAdapter()})
    app = _make_app(manager, monkeypatch)
    response = await app.test_client().get(
        "/astrbot_plugin_cerebra/memory/l3/graph?group_id=private:u1"
    )
    assert response.status_code == 200
    assert calls["random_scope"] == "private:u1"
    assert calls["expand"]["group_id"] == "private:u1"


@pytest.mark.asyncio
async def test_search_routes_forward_session_scope(monkeypatch):
    calls = {}

    class FakeAdapter:
        is_available = True

        async def search_nodes(self, keyword, limit, group_id=None):
            calls["nodes"] = (keyword, limit, group_id)
            return []

        async def search_edges(self, keyword, limit, group_id=None):
            calls["edges"] = (keyword, limit, group_id)
            return []

    manager = FakeManager({"l3_kg": FakeAdapter()})
    app = _make_app(manager, monkeypatch)
    client = app.test_client()
    await client.get(
        "/astrbot_plugin_cerebra/memory/l3/search/nodes?keyword=abc&group_id=private:u1"
    )
    await client.get(
        "/astrbot_plugin_cerebra/memory/l3/search/edges?keyword=abc&group_id=private:u1"
    )
    assert calls["nodes"] == ("abc", 20, "private:u1")
    assert calls["edges"] == ("abc", 20, "private:u1")
