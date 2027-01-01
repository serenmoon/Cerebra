"""L3 图谱会话范围（群聊 + 私聊）过滤测试。"""

import sqlite3

import pytest

from astrbot_plugin_cerebra.cerebra.l3_kg.adapter import L3KGAdapter
from astrbot_plugin_cerebra.cerebra.l3_kg.models import GraphEdge, GraphNode


@pytest.fixture
def l3_adapter():
    adapter = L3KGAdapter()
    adapter._db = sqlite3.connect(":memory:", check_same_thread=False)
    adapter._db.row_factory = sqlite3.Row
    adapter._db.execute("PRAGMA foreign_keys=ON")
    adapter._create_schema_unlocked()
    adapter._is_available = True
    return adapter


async def _add_node(
    adapter: L3KGAdapter,
    *,
    name: str,
    label: str = "Person",
    group_id: str = "",
    properties: dict | None = None,
    persona_id: str = "default",
) -> str:
    node = GraphNode(
        id="",
        label=label,
        name=name,
        content=name,
        confidence=0.9,
        group_id=group_id,
        properties=dict(properties or {}),
        persona_id=persona_id,
    )
    node.id = node.generate_id()
    assert await adapter.add_node(node)
    return node.id


async def _add_edge(adapter: L3KGAdapter, source: str, target: str) -> None:
    edge = GraphEdge(
        source_id=source,
        target_id=target,
        relation_type="RELATED_TO",
        confidence=0.9,
    )
    assert await adapter.add_edge(edge)


@pytest.mark.asyncio
async def test_list_session_scopes_separates_groups_private_and_sentinels(l3_adapter):
    await _add_node(l3_adapter, name="g1_person", group_id="group_1")
    await _add_node(
        l3_adapter, name="g1_pref", label="Preference", group_id="group_1"
    )
    await _add_node(l3_adapter, name="g2_person", group_id="group_2")
    await _add_node(l3_adapter, name="u1_explicit", group_id="private:u1")
    await _add_node(
        l3_adapter,
        name="legacy_u2",
        group_id="",
        properties={"user_id": "u2", "active_users": "u2,u3"},
    )
    await _add_node(
        l3_adapter,
        name="sentinel_u4",
        group_id="_no_group",
        properties={"user_id": "u4"},
    )
    await _add_node(l3_adapter, name="unattributed", group_id="")
    await _add_node(l3_adapter, name="g_p2", group_id="group_p2", persona_id="p2")

    scopes = await l3_adapter.list_session_scopes()
    assert scopes["groups"] == ["group_1", "group_2", "group_p2"]
    assert scopes["private_users"] == ["u1", "u2", "u3", "u4"]

    default_scopes = await l3_adapter.list_session_scopes(persona_id="default")
    assert "group_p2" not in default_scopes["groups"]
    assert default_scopes["groups"] == ["group_1", "group_2"]


@pytest.mark.asyncio
async def test_private_scope_matches_legacy_attribution_without_substring_leak(l3_adapter):
    g1 = await _add_node(l3_adapter, name="group_node", group_id="group_1")
    explicit = await _add_node(
        l3_adapter,
        name="u1_explicit",
        group_id="private:u1",
        properties={"user_id": "u1"},
    )
    active = await _add_node(
        l3_adapter,
        name="legacy_active",
        group_id="",
        properties={"active_users": "u1,u9"},
    )
    gid_csv = await _add_node(
        l3_adapter,
        name="legacy_gid",
        group_id="",
        properties={"group_ids": "private:u1"},
    )
    other = await _add_node(
        l3_adapter,
        name="legacy_other",
        group_id="",
        properties={"user_id": "u2", "active_users": "u2"},
    )
    substring_trap = await _add_node(
        l3_adapter,
        name="substring_trap",
        group_id="",
        properties={"active_users": "u11,u12"},
    )
    await _add_edge(l3_adapter, explicit, active)
    await _add_edge(l3_adapter, explicit, other)
    await _add_edge(l3_adapter, g1, g1)

    nodes = await l3_adapter.get_all_nodes(limit=100, group_id="private:u1")
    names = {node["name"] for node in nodes}
    assert names == {"u1_explicit", "legacy_active", "legacy_gid"}
    assert {explicit, active, gid_csv} == {node["id"] for node in nodes}
    assert "group_node" not in names
    assert "legacy_other" not in names
    assert "substring_trap" not in names
    assert substring_trap not in {node["id"] for node in nodes}

    group_nodes = await l3_adapter.get_all_nodes(limit=100, group_id="group_1")
    assert {node["name"] for node in group_nodes} == {"group_node"}

    searched = await l3_adapter.search_nodes("legacy", limit=20, group_id="private:u1")
    assert {node["name"] for node in searched} == {"legacy_active", "legacy_gid"}

    edges = await l3_adapter.get_all_edges(limit=100, group_id="private:u1")
    assert len(edges) == 1
    assert {edges[0]["source"]["id"], edges[0]["target"]["id"]} == {explicit, active}


@pytest.mark.asyncio
async def test_expand_and_random_person_respect_private_scope(l3_adapter):
    explicit = await _add_node(
        l3_adapter,
        name="u1_explicit",
        group_id="private:u1",
        properties={"user_id": "u1"},
    )
    active = await _add_node(
        l3_adapter,
        name="u1_active",
        group_id="",
        properties={"active_users": "u1"},
    )
    other = await _add_node(
        l3_adapter,
        name="u2_person",
        group_id="",
        properties={"user_id": "u2"},
    )
    group_person = await _add_node(
        l3_adapter, name="group_person", group_id="group_1"
    )
    await _add_edge(l3_adapter, explicit, active)
    await _add_edge(l3_adapter, explicit, other)
    await _add_edge(l3_adapter, explicit, group_person)

    nodes, edges = await l3_adapter.expand_from_node(
        explicit, depth=1, max_nodes=10, max_edges=10, group_id="private:u1"
    )
    assert {node["name"] for node in nodes} == {"u1_explicit", "u1_active"}
    assert len(edges) == 1
    assert {edges[0]["source"], edges[0]["target"]} == {explicit, active}

    picked = await l3_adapter.get_random_person_node(group_id="private:u1")
    assert picked is not None
    assert picked["id"] in {explicit, active}

    picked_group = await l3_adapter.get_random_person_node(group_id="group_1")
    assert picked_group is not None
    assert picked_group["id"] == group_person


@pytest.mark.asyncio
async def test_private_scope_tolerates_malformed_properties(l3_adapter):
    node_id = await _add_node(
        l3_adapter,
        name="broken_props",
        group_id="",
        properties={"user_id": "u1"},
    )
    l3_adapter._db.execute(
        "UPDATE nodes SET properties = ? WHERE id = ?", ("not-json", node_id),
    )
    l3_adapter._db.commit()

    nodes = await l3_adapter.get_all_nodes(limit=100, group_id="private:u1")
    assert nodes == []
    scopes = await l3_adapter.list_session_scopes()
    assert scopes["private_users"] == []
    assert scopes["groups"] == []


@pytest.mark.asyncio
async def test_empty_private_session_scope_matches_nothing(l3_adapter):
    await _add_node(l3_adapter, name="some_person", group_id="group_1")
    assert await l3_adapter.get_all_nodes(limit=100, group_id="private:") == []
    assert await l3_adapter.search_nodes("some", limit=10, group_id="private:") == []
    assert await l3_adapter.get_all_edges(limit=100, group_id="private:") == []
