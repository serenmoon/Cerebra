"""L2 重排序：MemoryReranker 的排序、兼容与降级测试。"""

import asyncio
from types import SimpleNamespace

import pytest

from astrbot_plugin_cerebra.cerebra.l2_memory.models import (
    MemoryEntry,
    MemorySearchResult,
)
from astrbot_plugin_cerebra.cerebra.l2_memory.reranker import MemoryReranker


def _candidate(idx: int) -> MemorySearchResult:
    return MemorySearchResult(
        entry=MemoryEntry(
            id=f"m{idx}",
            content=f"记忆内容{idx}",
            metadata={"scope": "group"},
        ),
        score=0.03 / (idx + 1),
        distance=0.97,
    )


class FakeRerankProvider:
    def __init__(self, provider_id="rerank-a", result=None, exc=None, delay=0):
        self.provider_config = {"id": provider_id}
        self._result = result
        self._exc = exc
        self._delay = delay
        self.calls = []

    async def rerank(self, query, documents, top_n=None):
        self.calls.append({"query": query, "documents": documents, "top_n": top_n})
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._exc is not None:
            raise self._exc
        return self._result


class FakeContext:
    def __init__(self, providers=None):
        self._providers = list(providers or [])
        self.provider_manager = SimpleNamespace(
            rerank_provider_insts=self._providers,
            inst_map={p.provider_config["id"]: p for p in self._providers},
        )

    def get_all_rerank_providers(self):
        return list(self._providers)

    def get_provider_by_id(self, provider_id):
        return self.provider_manager.inst_map.get(provider_id)


def _results(*pairs):
    return [
        SimpleNamespace(index=index, relevance_score=score)
        for index, score in pairs
    ]


@pytest.mark.asyncio
async def test_rerank_reorders_truncates_and_truncates_long_documents():
    candidates = [_candidate(i) for i in range(4)]
    provider = FakeRerankProvider(
        result=_results((3, 0.95), (1, 0.72), (0, 0.5), (2, 0.1))
    )
    reranker = MemoryReranker(FakeContext([provider]))

    results, meta = await reranker.rerank("查询词", candidates, top_k=2)

    assert [r.entry.id for r in results] == ["m3", "m1"]
    assert [r.score for r in results] == [0.95, 0.72]
    assert meta["status"] == "ok"
    assert meta["provider_id"] == "rerank-a"
    assert meta["candidates"] == 4
    assert meta["returned"] == 2
    assert provider.calls[0]["query"] == "查询词"
    assert len(provider.calls[0]["documents"]) == 4


@pytest.mark.asyncio
async def test_rerank_fills_missing_candidates_in_original_order():
    candidates = [_candidate(i) for i in range(4)]
    provider = FakeRerankProvider(result=_results((2, 0.9)))
    reranker = MemoryReranker(FakeContext([provider]))

    results, meta = await reranker.rerank("查询词", candidates, top_k=3)

    assert [r.entry.id for r in results] == ["m2", "m0", "m1"]
    assert meta["status"] == "ok"


@pytest.mark.asyncio
async def test_rerank_ignores_invalid_and_duplicate_indices():
    candidates = [_candidate(i) for i in range(3)]
    provider = FakeRerankProvider(
        result=[
            SimpleNamespace(index=99, relevance_score=0.99),
            SimpleNamespace(index=-1, relevance_score=0.98),
            SimpleNamespace(index=1, relevance_score=0.8),
            SimpleNamespace(index=1, relevance_score=0.2),
            {"index": 0, "relevance_score": 0.6},
        ]
    )
    reranker = MemoryReranker(FakeContext([provider]))

    results, meta = await reranker.rerank("查询词", candidates, top_k=2)

    assert [r.entry.id for r in results] == ["m1", "m0"]
    assert meta["status"] == "ok"


@pytest.mark.asyncio
async def test_rerank_timeout_falls_back_to_rrf_order():
    candidates = [_candidate(i) for i in range(3)]
    provider = FakeRerankProvider(result=_results((2, 0.99)), delay=0.2)
    reranker = MemoryReranker(FakeContext([provider]))

    results, meta = await reranker.rerank(
        "查询词", candidates, top_k=2, timeout_ms=50
    )

    assert [r.entry.id for r in results] == ["m0", "m1"]
    assert meta["status"] == "timeout"


@pytest.mark.asyncio
async def test_rerank_provider_error_falls_back_to_rrf_order():
    candidates = [_candidate(i) for i in range(3)]
    provider = FakeRerankProvider(exc=RuntimeError("provider down"))
    reranker = MemoryReranker(FakeContext([provider]))

    results, meta = await reranker.rerank("查询词", candidates, top_k=2)

    assert [r.entry.id for r in results] == ["m0", "m1"]
    assert meta["status"] == "error"


@pytest.mark.asyncio
async def test_rerank_empty_result_falls_back_to_rrf_order():
    candidates = [_candidate(i) for i in range(3)]
    provider = FakeRerankProvider(result=[])
    reranker = MemoryReranker(FakeContext([provider]))

    results, meta = await reranker.rerank("查询词", candidates, top_k=2)

    assert [r.entry.id for r in results] == ["m0", "m1"]
    assert meta["status"] == "empty"


@pytest.mark.asyncio
async def test_rerank_no_provider_is_graceful():
    reranker = MemoryReranker(FakeContext([]))

    results, meta = await reranker.rerank("查询词", [_candidate(0)], top_k=2)

    assert [r.entry.id for r in results] == ["m0"]
    assert meta["status"] == "unavailable"


@pytest.mark.asyncio
async def test_rerank_configured_provider_missing_does_not_fallback_to_other():
    provider = FakeRerankProvider(provider_id="rerank-a")
    reranker = MemoryReranker(FakeContext([provider]))

    results, meta = await reranker.rerank(
        "查询词", [_candidate(0)], top_k=2, provider_id="missing-id"
    )

    assert [r.entry.id for r in results] == ["m0"]
    assert meta["status"] == "unavailable"
    assert provider.calls == []


@pytest.mark.asyncio
async def test_rerank_uses_configured_provider_id():
    first = FakeRerankProvider(provider_id="rerank-a", result=_results((0, 0.1)))
    second = FakeRerankProvider(provider_id="rerank-b", result=_results((1, 0.9)))
    reranker = MemoryReranker(FakeContext([first, second]))

    results, meta = await reranker.rerank(
        "查询词", [_candidate(0), _candidate(1)], top_k=1, provider_id="rerank-b"
    )

    assert [r.entry.id for r in results] == ["m1"]
    assert meta["provider_id"] == "rerank-b"
    assert first.calls == []
    assert len(second.calls) == 1


@pytest.mark.asyncio
async def test_rerank_score_threshold_filters_low_scores():
    candidates = [_candidate(i) for i in range(3)]
    provider = FakeRerankProvider(
        result=_results((0, 0.8), (1, 0.4), (2, 0.1))
    )
    reranker = MemoryReranker(FakeContext([provider]))

    results, meta = await reranker.rerank(
        "查询词", candidates, top_k=3, score_threshold=0.5
    )

    assert [r.entry.id for r in results] == ["m0"]
    assert meta["status"] == "ok"
    assert meta["below_threshold"] == 2
