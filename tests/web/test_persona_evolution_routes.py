"""Web 人格自迭代路由测试：端点参数校验、错误码、jobs CRUD、语料统计不含原文

范本 tests/web/test_learning_routes.py；通过 Quart test_client +
FakeWebContext（捕获 register_web_api）+ FakeManager（替换组件管理器）
直接驱动全部端点。
"""

import json
import re
from inspect import iscoroutinefunction
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from quart import Quart, request

from astrbot_plugin_cerebra.cerebra.config import init_config
from astrbot_plugin_cerebra.cerebra.config.config import reset_config
from astrbot_plugin_cerebra.cerebra.persona_evolution import PersonaEvolutionStorage
from astrbot_plugin_cerebra.cerebra.persona_evolution.storage import (
    PE_EXPORT_VERSION,
)
from astrbot_plugin_cerebra.cerebra.persona_evolution.service import PersonaEvolutionService
from astrbot_plugin_cerebra.cerebra.web.routes import persona_evolution as pe_routes
from tests.persona_evolution.conftest import make_job, seed_samples
from tests.persona_evolution.fakes import (
    ANALYSIS_MODULE,
    GENERATION_MODULE,
    REVIEW_MODULE,
    FakeContext,
    FakeLLMManager,
    FakePersonaManager,
    good_analysis_json,
    good_generation_json,
    good_review_json,
)

PREFIX = "/astrbot_plugin_cerebra/persona-evolution"

BASE = "你是 Iris，一个群聊助手。"
CANDIDATE = BASE + "\n\n<!-- IRIS_EVOLUTION:BEGIN v1 -->\n旧风格\n<!-- IRIS_EVOLUTION:END -->\n"
# 受控模式首轮自动补标记：有效候选 = BASE + 标记区块（改 inner）
NEW_INNER = "新风格：短句为主"


class FakeWebContext:
    """模拟 AstrBot 的字符串路径参数分发，不使用 Quart 的类型转换器。"""

    def __init__(self):
        self.routes = []

    def register_web_api(self, route, handler, methods, desc):
        self.routes.append((route, handler, methods, desc))

    async def dispatch(self, subpath):
        for route, handler, methods, _ in self.routes:
            if request.method not in methods:
                continue
            # 与 AstrBot _plugin_api_route_pattern 一致：仅识别 name/path:name。
            chunks = []
            pos = 0
            for match in re.finditer(r"<(?:(path):)?([A-Za-z_][A-Za-z0-9_]*)>", route):
                chunks.append(re.escape(route[pos:match.start()]))
                name = match.group(2)
                value_pattern = ".*" if match.group(1) else "[^/]+"
                chunks.append(f"(?P<{name}>{value_pattern})")
                pos = match.end()
            chunks.append(re.escape(route[pos:]))
            matched = re.fullmatch("".join(chunks), f"/{subpath}")
            if matched:
                return await handler(**matched.groupdict())
        return {"error": "未找到该路由"}, 404


class FakeManager:
    """组件管理器 fake：认识 persona_evolution，可选提供 llm_manager（provider-info 用）"""

    def __init__(self, component, llm_manager=None):
        self._component = component
        self._llm_manager = llm_manager

    def get_component(self, name, type_=None):
        if name == "persona_evolution":
            return self._component
        if name == "llm_manager":
            return self._llm_manager
        return None


class FakeComponent:
    def __init__(self, storage, service, context, available=True):
        self.storage = storage
        self.service = service
        self.context = context
        self.is_available = available


def _full_candidate(base: str, inner: str = NEW_INNER) -> str:
    return (
        f"{base}\n\n<!-- IRIS_EVOLUTION:BEGIN v1 -->\n{inner}\n"
        "<!-- IRIS_EVOLUTION:END -->\n"
    )


@pytest.fixture
def web_env(tmp_path, monkeypatch):
    """装配：真实 storage/service + fake PersonaManager/LLM + Quart 测试应用"""
    init_config({"persona_evolution": {"enable": True}}, tmp_path)
    storage = PersonaEvolutionStorage(tmp_path / "pe.db")
    storage.init_schema()
    pm = FakePersonaManager()
    llm = FakeLLMManager()
    context = FakeContext(pm)
    service = PersonaEvolutionService(storage, context, llm_manager=llm)
    component = FakeComponent(storage, service, context)
    monkeypatch.setattr(
        pe_routes, "get_component_manager", lambda: FakeManager(component)
    )

    web_context = FakeWebContext()
    pe_routes.register_persona_evolution_routes(web_context)
    app = Quart("test_pe")
    app.add_url_rule(
        "/<path:subpath>", "dispatch", web_context.dispatch,
        methods=["GET", "POST", "PUT"],
    )

    yield SimpleNamespace(
        app=app, storage=storage, pm=pm, llm=llm, service=service, component=component
    )
    reset_config()


def _setup_llm(llm, candidate):
    llm.set_default(ANALYSIS_MODULE, good_analysis_json())
    llm.set_default(GENERATION_MODULE, good_generation_json(candidate))
    llm.set_default(REVIEW_MODULE, good_review_json())


DYNAMIC_ENDPOINTS = [
    ("GET", "jobs/{id}", "storage", "get_job"),
    ("PUT", "jobs/{id}", "storage", "get_job"),
    ("POST", "jobs/{id}/update", "storage", "get_job"),
    ("POST", "jobs/{id}/pause", "service", "pause_job"),
    ("POST", "jobs/{id}/resume", "service", "resume_job"),
    ("POST", "jobs/{id}/run", "service", "run_job"),
    ("GET", "jobs/{id}/revisions", "storage", "get_job"),
    ("POST", "jobs/{id}/conflict/adopt-current", "service", "adopt_current_for_conflict"),
    ("GET", "revisions/{id}", "storage", "get_revision"),
    ("POST", "revisions/{id}/approve", "service", "approve_revision"),
    ("POST", "revisions/{id}/reject", "service", "reject_revision"),
    ("POST", "revisions/{id}/rollback", "service", "rollback_to_revision"),
]


@pytest.mark.parametrize("method,path,target,operation", DYNAMIC_ENDPOINTS)
class TestDynamicRouting:
    @pytest.mark.asyncio
    async def test_dispatch_passes_integer_id(self, web_env, monkeypatch, method, path, target, operation):
        component = getattr(web_env, target)
        original = getattr(component, operation)
        spy = (AsyncMock if iscoroutinefunction(original) else Mock)(wraps=original)
        monkeypatch.setattr(component, operation, spy)
        resp = await web_env.app.test_client().open(
            f"{PREFIX}/{path.format(id='0009999')}", method=method, json={"name": "renamed"},
        )

        assert resp.status_code == 404
        assert (await resp.get_json())["error_code"] == "not_found"
        value = spy.call_args.args[0]
        assert type(value) is int
        assert value == 9999

    @pytest.mark.asyncio
    @pytest.mark.parametrize("invalid_id", ["abc", "1.5", "-1", "0", "+1", "1_0", "9223372036854775808"])
    async def test_invalid_id_returns_400(self, web_env, monkeypatch, method, path, target, operation, invalid_id):
        get_component = Mock(side_effect=AssertionError("非法 ID 不应进入业务层"))
        monkeypatch.setattr(pe_routes, "get_pe_component", get_component)
        resp = await web_env.app.test_client().open(
            f"{PREFIX}/{path.format(id=invalid_id)}", method=method, json={"name": "renamed"},
        )

        assert resp.status_code == 400
        assert (await resp.get_json())["error_code"] == "invalid_params"
        get_component.assert_not_called()


@pytest.mark.asyncio
async def test_all_registered_routes_use_supported_parameters():
    from astrbot_plugin_cerebra.cerebra.proactive.api import register_web_apis
    from astrbot_plugin_cerebra.cerebra.web import register_all_routes

    context = FakeWebContext()
    register_all_routes(context)
    stats = Mock()
    stats.get_group_detail.return_value = {"group_id": "group-123"}
    register_web_apis(
        context=context, plugin_name="astrbot_plugin_cerebra",
        state=Mock(), stats=stats, window=Mock(), kv_save=Mock(),
    )
    dynamic_routes = [route for route, *_ in context.routes if "<" in route]
    assert len(dynamic_routes) == len(DYNAMIC_ENDPOINTS) + 1
    for route in dynamic_routes:
        for parameter in re.findall(r"<([^>]+)>", route):
            assert re.fullmatch(r"(?:path:)?[A-Za-z_][A-Za-z0-9_]*", parameter), route

    app = Quart("test_all_dynamic_routes")
    app.add_url_rule("/<path:subpath>", "dispatch", context.dispatch)
    resp = await app.test_client().get(
        "/astrbot_plugin_cerebra/reply/stats/group/group-123"
    )
    assert resp.status_code == 200
    assert (await resp.get_json())["group_id"] == "group-123"
    stats.get_group_detail.assert_called_once_with("group-123")


class TestPersonas:
    @pytest.mark.asyncio
    async def test_list_goals(self, web_env):
        resp = await web_env.app.test_client().get(f"{PREFIX}/goals")
        data = await resp.get_json()

        assert resp.status_code == 200
        assert data["success"] is True
        by_id = {goal["preset_id"]: goal for goal in data["goals"]}
        assert by_id["natural"]["display_name"] == "自然拟人"
        assert "去鱼八股" in by_id["natural"]["text"]
        assert "这个我认" in by_id["natural"]["text"]
        assert by_id["custom"]["text"] == ""

    @pytest.mark.asyncio
    async def test_list_personas_marks_default(self, web_env):
        web_env.pm.add_persona("default", "默认人格")
        web_env.pm.add_persona("p1", "人格一")
        make_job(web_env.storage, "p1")

        resp = await web_env.app.test_client().get(f"{PREFIX}/personas")
        data = await resp.get_json()

        assert resp.status_code == 200
        assert data["success"] is True
        assert data["degraded"] is False
        by_id = {p["persona_id"]: p for p in data["personas"]}
        assert by_id["default"]["is_default"] is True
        assert by_id["default"]["iterable"] is False
        assert by_id["p1"]["iterable"] is True
        assert by_id["p1"]["has_job"] is True

    @pytest.mark.asyncio
    async def test_list_personas_degraded_without_manager(self, web_env):
        web_env.context_persona_backup = web_env.component.context.persona_manager
        web_env.component.context.persona_manager = None

        resp = await web_env.app.test_client().get(f"{PREFIX}/personas")
        data = await resp.get_json()

        assert data["success"] is True
        assert data["personas"] == []
        assert data["degraded"] is True

    @pytest.mark.asyncio
    async def test_clone_default(self, web_env):
        web_env.pm.add_persona("default", "默认人格内容")

        resp = await web_env.app.test_client().post(
            f"{PREFIX}/personas/clone-default", json={"persona_id": "p2"}
        )
        data = await resp.get_json()

        assert data["success"] is True, data
        assert web_env.pm.get_prompt("p2") == "默认人格内容"
        # 只创建，不修改 default
        assert web_env.pm.get_prompt("default") == "默认人格内容"

    @pytest.mark.asyncio
    async def test_clone_default_validation(self, web_env):
        web_env.pm.add_persona("default", "默认人格内容")
        client = web_env.app.test_client()

        # 缺少 persona_id
        resp = await client.post(f"{PREFIX}/personas/clone-default", json={})
        assert resp.status_code == 400
        assert (await resp.get_json())["error_code"] == "invalid_params"
        # persona_id 不能为 default
        resp = await client.post(
            f"{PREFIX}/personas/clone-default", json={"persona_id": "default"}
        )
        assert resp.status_code == 400
        # 重复 id（create_persona 抛错 → 400）
        resp = await client.post(
            f"{PREFIX}/personas/clone-default", json={"persona_id": "p2"}
        )
        assert (await resp.get_json())["success"] is True
        resp = await client.post(
            f"{PREFIX}/personas/clone-default", json={"persona_id": "p2"}
        )
        assert resp.status_code == 400


class TestProviderInfo:
    """GET /provider-info：只读返回宿主默认/模块 Provider 配置与私聊采集开关，全部容错。"""

    @staticmethod
    def _install(
        monkeypatch,
        manager=None,
        llm_manager=...,
        collect_private=None,
        module_provider=None,
        module_review_provider=None,
    ):
        if manager is None:
            manager = FakeManager(None, llm_manager=None if llm_manager is ... else llm_manager)
        monkeypatch.setattr(pe_routes, "get_component_manager", lambda: manager)
        values = {}
        if collect_private is not None:
            values["persona_evolution.collect_private"] = collect_private
        if module_provider is not None:
            values["persona_evolution.provider"] = module_provider
        if module_review_provider is not None:
            values["persona_evolution.review_provider"] = module_review_provider
        if values:
            monkeypatch.setattr(
                pe_routes,
                "get_config",
                lambda: SimpleNamespace(
                    get=lambda key, default=None: values.get(key, default)
                ),
            )

    @pytest.mark.asyncio
    async def test_returns_llm_default_provider_and_collect_private(self, web_env, monkeypatch):
        llm = SimpleNamespace(
            is_available=True,
            _get_default_provider=Mock(return_value="  astrbot:openai:gpt-4.1  "),
        )
        self._install(monkeypatch, llm_manager=llm)

        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()

        assert resp.status_code == 200
        assert data == {
            "success": True,
            "available": True,
            "default_provider_id": "astrbot:openai:gpt-4.1",
            "module_provider_id": None,
            "module_review_provider_id": None,
            "collect_private": False,
        }
        llm._get_default_provider.assert_called_once_with()

    @pytest.mark.asyncio
    async def test_collect_private_true_from_config(self, web_env, monkeypatch):
        self._install(
            monkeypatch,
            llm_manager=SimpleNamespace(is_available=True, _get_default_provider=lambda: "p1"),
            collect_private=True,
        )

        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()

        assert data["success"] is True
        assert data["collect_private"] is True
        assert data["default_provider_id"] == "p1"

    @pytest.mark.asyncio
    async def test_returns_module_provider_and_review_provider_config(self, web_env, monkeypatch):
        """R2：同时返回 persona_evolution.provider / review_provider，供前端计算实际生效路由。"""
        self._install(
            monkeypatch,
            llm_manager=SimpleNamespace(is_available=True, _get_default_provider=lambda: "host-default"),
            collect_private=True,
            module_provider="  astrbot:openai:gpt-4.1  ",
            module_review_provider="  astrbot:anthropic:claude-sonnet-4  ",
        )

        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()

        assert resp.status_code == 200
        assert data == {
            "success": True,
            "available": True,
            "default_provider_id": "host-default",
            "module_provider_id": "astrbot:openai:gpt-4.1",
            "module_review_provider_id": "astrbot:anthropic:claude-sonnet-4",
            "collect_private": True,
        }

    @pytest.mark.asyncio
    async def test_module_provider_config_normalizes_blank_and_survives_unavailable_llm(
        self, web_env, monkeypatch
    ):
        self._install(
            monkeypatch,
            llm_manager=SimpleNamespace(is_available=False),
            module_provider="   ",
            module_review_provider="review-only",
        )
        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()

        assert data["available"] is False
        assert data["default_provider_id"] is None
        # 空白归一为 None；即便宿主 LLMManager 不可用，模块配置仍如实返回给前端
        assert data["module_provider_id"] is None
        assert data["module_review_provider_id"] == "review-only"

    @pytest.mark.asyncio
    async def test_real_config_file_module_provider_keys_are_read(self, web_env, monkeypatch, tmp_path):
        """用真实 init_config 验证读取的是 persona_evolution.provider / review_provider 扁平键。"""
        reset_config()
        init_config(
            {
                "persona_evolution": {
                    "enable": True,
                    "provider": "module-gen",
                    "review_provider": "module-review",
                    "collect_private": True,
                }
            },
            tmp_path,
        )
        try:
            resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
            data = await resp.get_json()
        finally:
            # 恢复 fixture 建立的配置，避免影响同用例尾部 reset 之外的后续读取
            reset_config()
            init_config({"persona_evolution": {"enable": True}}, tmp_path)
        assert data["module_provider_id"] == "module-gen"
        assert data["module_review_provider_id"] == "module-review"
        assert data["collect_private"] is True

    @pytest.mark.asyncio
    async def test_missing_llm_manager_is_tolerated(self, web_env):
        # 默认 FakeManager 只认识 persona_evolution：llm_manager 返回 None
        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()

        assert resp.status_code == 200
        assert data == {
            "success": True,
            "available": False,
            "default_provider_id": None,
            "module_provider_id": None,
            "module_review_provider_id": None,
            "collect_private": False,
        }

    @pytest.mark.asyncio
    async def test_unavailable_llm_manager_is_not_called(self, web_env, monkeypatch):
        getter = Mock(side_effect=AssertionError("不可用的 LLMManager 不应读取默认 Provider"))
        self._install(
            monkeypatch,
            llm_manager=SimpleNamespace(is_available=False, _get_default_provider=getter),
        )

        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()

        assert resp.status_code == 200
        assert data["available"] is False
        assert data["default_provider_id"] is None
        getter.assert_not_called()

    @pytest.mark.asyncio
    async def test_backend_fallback_when_manager_getter_missing(self, web_env, monkeypatch):
        llm = SimpleNamespace(
            is_available=True,
            _backend=SimpleNamespace(default_provider_id=lambda: "backend-default"),
        )
        self._install(monkeypatch, llm_manager=llm)

        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()

        assert data["available"] is True
        assert data["default_provider_id"] == "backend-default"

    @pytest.mark.asyncio
    async def test_provider_read_failure_and_empty_value_degrade_to_none(self, web_env, monkeypatch):
        llm = SimpleNamespace(
            is_available=True,
            _get_default_provider=Mock(side_effect=RuntimeError("backend not ready")),
        )
        self._install(monkeypatch, llm_manager=llm)

        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()
        assert resp.status_code == 200
        assert data["success"] is True
        assert data["available"] is True
        assert data["default_provider_id"] is None

        llm._get_default_provider = Mock(return_value="   ")
        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()
        assert data["available"] is True
        assert data["default_provider_id"] is None

    @pytest.mark.asyncio
    async def test_manager_and_config_failures_are_tolerated(self, web_env, monkeypatch):
        class ExplodingManager:
            def get_component(self, name, type_=None):
                raise RuntimeError("manager exploded")

        monkeypatch.setattr(
            pe_routes, "get_config", Mock(side_effect=RuntimeError("config not initialized"))
        )
        self._install(monkeypatch, manager=ExplodingManager())

        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()

        assert resp.status_code == 200
        assert data == {
            "success": True,
            "available": False,
            "default_provider_id": None,
            "module_provider_id": None,
            "module_review_provider_id": None,
            "collect_private": False,
        }

    @pytest.mark.asyncio
    async def test_manager_lookup_exception_is_tolerated(self, web_env, monkeypatch):
        monkeypatch.setattr(
            pe_routes, "get_component_manager", Mock(side_effect=RuntimeError("not ready"))
        )
        resp = await web_env.app.test_client().get(f"{PREFIX}/provider-info")
        data = await resp.get_json()

        assert resp.status_code == 200
        assert data["success"] is True
        assert data["available"] is False
        assert data["default_provider_id"] is None


class TestJobsCrud:
    @pytest.mark.asyncio
    async def test_job_include_private_roundtrip(self, web_env):
        web_env.pm.add_persona("p2", BASE)
        client = web_env.app.test_client()

        # 类型非法直接 400
        resp = await client.post(
            f"{PREFIX}/jobs", json={"persona_id": "p2", "include_private": "yes"}
        )
        assert resp.status_code == 400

        # 创建时开启
        resp = await client.post(
            f"{PREFIX}/jobs", json={"persona_id": "p2", "include_private": True}
        )
        assert resp.status_code == 200
        job = (await resp.get_json())["job"]
        assert job["include_private"] is True

        # 更新为关闭
        resp = await client.put(
            f"{PREFIX}/jobs/{job['id']}", json={"include_private": False}
        )
        assert resp.status_code == 200
        assert (await resp.get_json())["job"]["include_private"] is False

    @pytest.mark.asyncio
    async def test_create_job_validation(self, web_env):
        web_env.pm.add_persona("p1", BASE)
        client = web_env.app.test_client()

        # 缺 persona_id
        resp = await client.post(f"{PREFIX}/jobs", json={})
        assert resp.status_code == 400
        assert (await resp.get_json())["error_code"] == "invalid_params"
        # default 不可直接迭代
        resp = await client.post(f"{PREFIX}/jobs", json={"persona_id": "default"})
        assert resp.status_code == 400
        # 非法枚举
        resp = await client.post(
            f"{PREFIX}/jobs", json={"persona_id": "p1", "edit_mode": "bogus"}
        )
        assert resp.status_code == 400
        resp = await client.post(
            f"{PREFIX}/jobs", json={"persona_id": "p1", "approval_mode": "bogus"}
        )
        assert resp.status_code == 400
        # 非法目标预设
        resp = await client.post(
            f"{PREFIX}/jobs", json={"persona_id": "p1", "goal_preset_id": "bogus"}
        )
        assert resp.status_code == 400
        # custom 预设缺 custom_goal
        resp = await client.post(
            f"{PREFIX}/jobs", json={"persona_id": "p1", "goal_preset_id": "custom"}
        )
        assert resp.status_code == 400
        # 范围参数类型错误
        resp = await client.post(
            f"{PREFIX}/jobs", json={"persona_id": "p1", "source_group_ids": "g1"}
        )
        assert resp.status_code == 400
        # 数值越界
        resp = await client.post(
            f"{PREFIX}/jobs", json={"persona_id": "p1", "trigger_sample_count": 0}
        )
        assert resp.status_code == 400
        # Persona 不存在
        resp = await client.post(f"{PREFIX}/jobs", json={"persona_id": "ghost"})
        assert resp.status_code == 400
        assert (await resp.get_json())["error_code"] == "persona_not_found"

    @pytest.mark.asyncio
    async def test_create_get_update_job(self, web_env):
        web_env.pm.add_persona("p1", BASE)
        seed_samples(web_env.storage, 5)
        client = web_env.app.test_client()

        resp = await client.post(
            f"{PREFIX}/jobs",
            json={
                "persona_id": "p1",
                "name": "测试任务",
                "edit_mode": "managed_block",
                "approval_mode": "manual",
                "trigger_sample_count": 50,
                "source_group_ids": ["g1"],
            },
        )
        data = await resp.get_json()
        assert data["success"] is True, data
        job = data["job"]
        job_id = job["id"]
        assert job["approval_mode"] == "manual"
        # 创建基线 = 创建时最新 Sample ID
        assert job["last_sample_cursor"] == web_env.storage.get_latest_sample_id()

        # 重复创建 → 409 job_already_exists
        resp = await client.post(f"{PREFIX}/jobs", json={"persona_id": "p1"})
        assert resp.status_code == 409
        assert (await resp.get_json())["error_code"] == "job_already_exists"

        # 列表
        resp = await client.get(f"{PREFIX}/jobs")
        jobs = (await resp.get_json())["jobs"]
        assert len(jobs) == 1
        assert jobs[0]["sample_total"] == 5

        # 详情
        resp = await client.get(f"{PREFIX}/jobs/{job_id}")
        data = await resp.get_json()
        assert data["job"]["name"] == "测试任务"
        assert data["runs"] == [] and data["revisions"] == []

        # 更新
        resp = await client.put(
            f"{PREFIX}/jobs/{job_id}",
            json={"name": "改名", "approval_mode": "auto", "min_interval_hours": 12},
        )
        data = await resp.get_json()
        assert data["success"] is True, data
        assert data["job"]["name"] == "改名"
        assert data["job"]["approval_mode"] == "auto"
        assert data["job"]["min_interval_hours"] == 12

        # 插件页桥接层使用 POST 更新别名，与 PUT 契约一致。
        resp = await client.post(
            f"{PREFIX}/jobs/{job_id}/update",
            json={"name": "桥接更新"},
        )
        data = await resp.get_json()
        assert data["success"] is True, data
        assert data["job"]["name"] == "桥接更新"

        # 不允许的字段
        resp = await client.put(f"{PREFIX}/jobs/{job_id}", json={"persona_id": "x"})
        assert resp.status_code == 400
        resp = await client.put(f"{PREFIX}/jobs/{job_id}", json={"status": "paused"})
        assert resp.status_code == 400
        # 空更新
        resp = await client.put(f"{PREFIX}/jobs/{job_id}", json={})
        assert resp.status_code == 400

        # 不存在 → 404
        resp = await client.get(f"{PREFIX}/jobs/9999")
        assert resp.status_code == 404
        assert (await resp.get_json())["error_code"] == "not_found"
        resp = await client.put(f"{PREFIX}/jobs/9999", json={"name": "x"})
        assert resp.status_code == 404


class TestJobActions:
    @pytest.mark.asyncio
    async def test_pause_resume(self, web_env):
        job_id = make_job(web_env.storage, "p1")
        client = web_env.app.test_client()

        resp = await client.post(f"{PREFIX}/jobs/{job_id}/pause")
        assert (await resp.get_json())["success"] is True
        assert web_env.storage.get_job(job_id).status == "paused"

        # 重复暂停 → 400 invalid_params
        resp = await client.post(f"{PREFIX}/jobs/{job_id}/pause")
        assert resp.status_code == 400
        assert (await resp.get_json())["error_code"] == "invalid_params"

        resp = await client.post(f"{PREFIX}/jobs/{job_id}/resume")
        assert (await resp.get_json())["success"] is True
        assert web_env.storage.get_job(job_id).status == "active"

        # 不存在 → 404
        resp = await client.post(f"{PREFIX}/jobs/9999/pause")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_run_insufficient_samples(self, web_env):
        web_env.pm.add_persona("p1", BASE)
        job_id = make_job(web_env.storage, "p1")
        client = web_env.app.test_client()

        resp = await client.post(f"{PREFIX}/jobs/{job_id}/run")

        assert resp.status_code == 400
        data = await resp.get_json()
        assert data["success"] is False
        assert data["error_code"] == "insufficient_samples"


class TestRevisionEndpoints:
    async def _make_candidate(self, web_env, client):
        """手动审批 Job 跑一轮停在 candidate，返回 (job_id, revision_id)"""
        web_env.pm.add_persona("p1", BASE)
        seed_samples(web_env.storage, 25)
        job_id = make_job(web_env.storage, "p1", approval_mode="manual")
        _setup_llm(web_env.llm, _full_candidate(BASE))
        resp = await client.post(f"{PREFIX}/jobs/{job_id}/run")
        data = await resp.get_json()
        assert data["success"] is True, data
        return job_id, data["revision_id"]

    @pytest.mark.asyncio
    async def test_list_and_get_revision(self, web_env):
        client = web_env.app.test_client()
        job_id, rev_id = await self._make_candidate(web_env, client)

        resp = await client.get(f"{PREFIX}/jobs/{job_id}/revisions")
        data = await resp.get_json()
        assert data["success"] is True
        assert len(data["revisions"]) == 1
        revision = data["revisions"][0]
        assert revision["status"] == "candidate"
        assert revision["result_prompt"]  # 时间线含完整快照供 Diff

        # 状态过滤
        resp = await client.get(f"{PREFIX}/jobs/{job_id}/revisions?status=applied")
        assert (await resp.get_json())["revisions"] == []
        # 非法状态过滤 → 400
        resp = await client.get(f"{PREFIX}/jobs/{job_id}/revisions?status=bogus")
        assert resp.status_code == 400
        # 非法 limit → 400
        resp = await client.get(f"{PREFIX}/jobs/{job_id}/revisions?limit=0")
        assert resp.status_code == 400
        # Job 不存在 → 404
        resp = await client.get(f"{PREFIX}/jobs/9999/revisions")
        assert resp.status_code == 404

        # 单个 Revision
        resp = await client.get(f"{PREFIX}/revisions/{rev_id}")
        data = await resp.get_json()
        assert data["revision"]["id"] == rev_id
        assert data["revision"]["validation"]["passed"] is True
        resp = await client.get(f"{PREFIX}/revisions/9999")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_approve_and_reject(self, web_env):
        client = web_env.app.test_client()
        job_id, rev_id = await self._make_candidate(web_env, client)

        # 批准 → 发布
        resp = await client.post(f"{PREFIX}/revisions/{rev_id}/approve")
        data = await resp.get_json()
        assert data["success"] is True, data
        assert web_env.pm.get_prompt("p1") == _full_candidate(BASE)
        # 已发布不能再批准
        resp = await client.post(f"{PREFIX}/revisions/{rev_id}/approve")
        assert resp.status_code == 400
        assert (await resp.get_json())["error_code"] == "invalid_params"

        # 再生成一个 candidate 用于拒绝
        rev2 = (await self._make_candidate_round2(web_env, client, job_id))
        resp = await client.post(
            f"{PREFIX}/revisions/{rev2}/reject", json={"reason": "改动太激进"}
        )
        assert (await resp.get_json())["success"] is True
        revision = web_env.storage.get_revision(rev2)
        assert revision.status == "rejected"
        assert revision.decision_reason == "改动太激进"

    async def _make_candidate_round2(self, web_env, client, job_id):
        current = web_env.pm.get_prompt("p1")
        web_env.llm.push(
            GENERATION_MODULE,
            good_generation_json(current.replace(NEW_INNER, "再改")),
        )
        web_env.storage.update_job(job_id, {"approval_mode": "manual"})
        resp = await client.post(f"{PREFIX}/jobs/{job_id}/run")
        data = await resp.get_json()
        assert data["success"] is True, data
        return data["revision_id"]

    @pytest.mark.asyncio
    async def test_approve_conflict_returns_409(self, web_env):
        client = web_env.app.test_client()
        job_id, rev_id = await self._make_candidate(web_env, client)
        web_env.pm.external_edit("p1", "外部编辑")

        resp = await client.post(f"{PREFIX}/revisions/{rev_id}/approve")

        assert resp.status_code == 409
        data = await resp.get_json()
        assert data["error_code"] == "external_change"
        assert web_env.storage.get_job(job_id).status == "conflict"

    @pytest.mark.asyncio
    async def test_rollback_endpoint(self, web_env):
        web_env.pm.add_persona("p1", BASE)
        seed_samples(web_env.storage, 100)
        job_id = make_job(web_env.storage, "p1")
        _setup_llm(web_env.llm, _full_candidate(BASE))
        client = web_env.app.test_client()

        r1 = await (await client.post(f"{PREFIX}/jobs/{job_id}/run")).get_json()
        assert r1["success"] is True, r1
        v1 = r1["revision_id"]
        web_env.llm.push(
            GENERATION_MODULE,
            good_generation_json(
                web_env.pm.get_prompt("p1").replace(NEW_INNER, "二版")
            ),
        )
        r2 = await (await client.post(f"{PREFIX}/jobs/{job_id}/run")).get_json()
        assert r2["success"] is True, r2

        resp = await client.post(f"{PREFIX}/revisions/{v1}/rollback")
        data = await resp.get_json()
        assert data["success"] is True, data
        assert web_env.pm.get_prompt("p1") == _full_candidate(BASE)
        new_rev = web_env.storage.get_revision(data["revision_id"])
        assert new_rev.status == "rollback"
        assert new_rev.trigger_type == "rollback"

    @pytest.mark.asyncio
    async def test_adopt_current_endpoint(self, web_env):
        web_env.pm.add_persona("p1", BASE)
        seed_samples(web_env.storage, 100)
        job_id = make_job(web_env.storage, "p1")
        _setup_llm(web_env.llm, _full_candidate(BASE))
        client = web_env.app.test_client()

        r1 = await (await client.post(f"{PREFIX}/jobs/{job_id}/run")).get_json()
        assert r1["success"] is True, r1

        # 非冲突状态 → 400
        resp = await client.post(f"{PREFIX}/jobs/{job_id}/conflict/adopt-current")
        assert resp.status_code == 400
        assert (await resp.get_json())["error_code"] == "invalid_params"

        # 制造冲突
        web_env.pm.external_edit("p1", "外部版本")
        resp = await client.post(f"{PREFIX}/jobs/{job_id}/run")
        assert resp.status_code == 409
        assert (await resp.get_json())["error_code"] == "external_change"

        # 采纳外部版本为新基线
        resp = await client.post(f"{PREFIX}/jobs/{job_id}/conflict/adopt-current")
        data = await resp.get_json()
        assert data["success"] is True, data
        assert web_env.storage.get_job(job_id).status == "active"


class TestSamplesEndpoints:
    @pytest.mark.asyncio
    async def test_stats_contains_no_raw_text(self, web_env):
        seed_samples(web_env.storage, 5, text_prefix="独特语料文本xyz")
        seed_samples(web_env.storage, 3, group_id="g2", user_id="u2", start=100)

        resp = await web_env.app.test_client().get(f"{PREFIX}/samples/stats")
        data = await resp.get_json()
        body = await resp.get_data(as_text=True)

        assert data["success"] is True
        stats = data["stats"]
        assert stats["total"] == 8
        assert len(stats["by_group"]) == 2
        assert stats["by_day"]
        # 不返回任何原文
        assert "独特语料文本xyz" not in body
        assert "normalized_text" not in body

    @pytest.mark.asyncio
    async def test_clear_samples(self, web_env):
        seed_samples(web_env.storage, 5, group_id="g1")
        seed_samples(web_env.storage, 3, group_id="g2", start=100)
        client = web_env.app.test_client()

        # 按群清除
        resp = await client.post(f"{PREFIX}/samples/clear", json={"group_id": "g1"})
        data = await resp.get_json()
        assert data["deleted"] == 5
        assert web_env.storage.count_samples() == 3

        # 全部清除
        resp = await client.post(f"{PREFIX}/samples/clear", json={})
        assert (await resp.get_json())["deleted"] == 3
        assert web_env.storage.count_samples() == 0


class TestExportImportEndpoints:
    @pytest.mark.asyncio
    async def test_export_default_excludes_samples(self, web_env):
        make_job(web_env.storage, "p1")
        seed_samples(web_env.storage, 5)
        client = web_env.app.test_client()

        resp = await client.get(f"{PREFIX}/export")
        assert resp.status_code == 200
        data = json.loads(await resp.get_data(as_text=True))
        assert data["version"] == PE_EXPORT_VERSION
        assert len(data["jobs"]) == 1
        assert data["samples"] == []

        # include_samples=true 含脱敏语料
        resp = await client.get(f"{PREFIX}/export?include_samples=true")
        data = json.loads(await resp.get_data(as_text=True))
        assert len(data["samples"]) == 5

    @pytest.mark.asyncio
    async def test_import_endpoint(self, web_env):
        make_job(web_env.storage, "p1")
        seed_samples(web_env.storage, 3)
        exported = web_env.storage.export_all(include_samples=True)
        client = web_env.app.test_client()

        # 缺 data → 400
        resp = await client.post(f"{PREFIX}/import", json={})
        assert resp.status_code == 400

        # 重复导入（同库存）→ 跳过
        resp = await client.post(
            f"{PREFIX}/import", json={"data": exported, "skip_duplicates": True}
        )
        data = await resp.get_json()
        assert data["success"] is True, data
        assert data["stats"]["skipped_jobs"] == 1
        # 语料按 dedupe_hash 去重
        assert data["stats"]["imported_samples"] == 0


class TestUnavailable:
    @pytest.mark.asyncio
    async def test_component_unavailable_returns_503(self, web_env, monkeypatch):
        monkeypatch.setattr(
            pe_routes, "get_component_manager", lambda: FakeManager(None)
        )
        client = web_env.app.test_client()

        for method, path, kwargs in [
            ("get", f"{PREFIX}/jobs", {}),
            ("get", f"{PREFIX}/personas", {}),
            ("post", f"{PREFIX}/jobs", {"json": {"persona_id": "p1"}}),
            ("get", f"{PREFIX}/samples/stats", {}),
            ("get", f"{PREFIX}/export", {}),
        ]:
            resp = await getattr(client, method)(path, **kwargs)
            assert resp.status_code == 503, path
            assert (await resp.get_json())["success"] is False


# ======================================================================
# scope id（source_group_ids / source_user_ids）边界
#
# 2026-12-15：webchat 私聊会话键
#   private:webchat:FriendMessage:webchat:柠夏|<uuid> = 77 字符
# 旧上限 _MAX_SCOPE_ID_LEN=64 会把插件自己采集、并在下拉里提供的 id 拒掉，
# 导致「人格自迭代 → 编辑任务」保存 400。上限已提到 256。
# ======================================================================

WEBCHAT_PRIVATE_ID = (
    "private:webchat:FriendMessage:webchat:柠夏|"
    "f8cc1509-1fcf-45ac-b84a-7a3cffd08606"
)
TELEGRAM_PRIVATE_ID = "private:telegram:FriendMessage:8495766039"


class TestScopeIdValidation:
    @pytest.mark.asyncio
    async def test_webchat_private_id_saves_and_roundtrips(self, web_env):
        assert len(WEBCHAT_PRIVATE_ID) == 77
        web_env.pm.add_persona("p1", BASE)
        client = web_env.app.test_client()

        resp = await client.post(
            f"{PREFIX}/jobs",
            json={"persona_id": "p1", "source_group_ids": [WEBCHAT_PRIVATE_ID]},
        )
        assert resp.status_code == 200, await resp.get_json()
        job = (await resp.get_json())["job"]
        assert job["source_group_ids"] == [WEBCHAT_PRIVATE_ID]

        # 重新读取逐字节一致
        resp = await client.get(f"{PREFIX}/jobs/{job['id']}")
        assert (await resp.get_json())["job"]["source_group_ids"] == [
            WEBCHAT_PRIVATE_ID
        ]

        # 再次编辑仍可保存（多平台混存）
        resp = await client.put(
            f"{PREFIX}/jobs/{job['id']}",
            json={
                "source_group_ids": [
                    WEBCHAT_PRIVATE_ID,
                    TELEGRAM_PRIVATE_ID,
                    "987654321",
                ]
            },
        )
        assert resp.status_code == 200, await resp.get_json()
        assert (await resp.get_json())["job"]["source_group_ids"] == [
            WEBCHAT_PRIVATE_ID,
            TELEGRAM_PRIVATE_ID,
            "987654321",
        ]

    @pytest.mark.asyncio
    async def test_scope_id_length_boundary(self, web_env):
        web_env.pm.add_persona("p1", BASE)
        client = web_env.app.test_client()
        resp = await client.post(f"{PREFIX}/jobs", json={"persona_id": "p1"})
        job_id = (await resp.get_json())["job"]["id"]

        for length in (64, 65, 256):
            resp = await client.put(
                f"{PREFIX}/jobs/{job_id}",
                json={"source_group_ids": ["x" * length]},
            )
            assert resp.status_code == 200, length

        resp = await client.put(
            f"{PREFIX}/jobs/{job_id}",
            json={"source_group_ids": ["x" * 257]},
        )
        assert resp.status_code == 400
        assert "超长元素" in (await resp.get_json())["error"]

        # source_user_ids 同样受保护
        resp = await client.put(
            f"{PREFIX}/jobs/{job_id}", json={"source_user_ids": ["u" * 256]}
        )
        assert resp.status_code == 200
        resp = await client.put(
            f"{PREFIX}/jobs/{job_id}", json={"source_user_ids": ["u" * 257]}
        )
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_scope_id_still_rejects_bad_values(self, web_env):
        web_env.pm.add_persona("p1", BASE)
        client = web_env.app.test_client()
        resp = await client.post(f"{PREFIX}/jobs", json={"persona_id": "p1"})
        job_id = (await resp.get_json())["job"]["id"]

        for bad in ([""], ["   "], [123], "g1"):
            resp = await client.put(
                f"{PREFIX}/jobs/{job_id}", json={"source_group_ids": bad}
            )
            assert resp.status_code == 400, bad

        resp = await client.put(
            f"{PREFIX}/jobs/{job_id}",
            json={"source_group_ids": ["g"] * 101},
        )
        assert resp.status_code == 400


class TestImportScopeIdValidation:
    @pytest.mark.asyncio
    async def test_import_accepts_77_char_webchat_id(self, web_env):
        client = web_env.app.test_client()
        payload = {
            "data": {
                "version": PE_EXPORT_VERSION,
                "jobs": [
                    {
                        "persona_id": "p1",
                        "name": "webchat",
                        "source_group_ids": [WEBCHAT_PRIVATE_ID],
                    }
                ],
            }
        }
        resp = await client.post(f"{PREFIX}/import", json=payload)
        assert resp.status_code == 200
        stats = (await resp.get_json())["stats"]
        assert stats["imported_jobs"] == 1
        assert stats["error_count"] == 0
        job = web_env.storage.get_job_by_persona("p1")
        assert job is not None and job.source_group_ids == [WEBCHAT_PRIVATE_ID]

    @pytest.mark.asyncio
    async def test_import_rejects_overlong_scope_id(self, web_env):
        client = web_env.app.test_client()
        payload = {
            "data": {
                "version": PE_EXPORT_VERSION,
                "jobs": [
                    {
                        "persona_id": "p1",
                        "name": "bad",
                        "source_group_ids": ["x" * 257],
                    }
                ],
            }
        }
        resp = await client.post(f"{PREFIX}/import", json=payload)
        assert resp.status_code == 200
        stats = (await resp.get_json())["stats"]
        assert stats["imported_jobs"] == 0
        assert stats["error_count"] == 1
        assert web_env.storage.get_job_by_persona("p1") is None

    @pytest.mark.asyncio
    async def test_import_rejects_empty_scope_id(self, web_env):
        client = web_env.app.test_client()
        payload = {
            "data": {
                "version": PE_EXPORT_VERSION,
                "jobs": [
                    {"persona_id": "p1", "name": "empty", "source_group_ids": [""]}
                ],
            }
        }
        resp = await client.post(f"{PREFIX}/import", json=payload)
        assert resp.status_code == 200
        stats = (await resp.get_json())["stats"]
        assert stats["imported_jobs"] == 0
        assert stats["error_count"] == 1
