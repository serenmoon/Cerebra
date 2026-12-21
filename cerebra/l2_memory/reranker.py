"""L2 记忆重排序：把 RRF 融合候选交给 AstrBot Rerank Provider。

设计原则：
- 不 import 宿主 Provider 类型，只通过 duck typing 调用 ``rerank``；
- Provider 未配置、不可用、超时、返回异常或空结果时，一律回退到原融合顺序；
- 不阻塞、不抛错：重排序只是提升排序质量，不应让记忆检索失败。

候选池由 ``l2_rerank_candidate_top_k`` 控制（默认 20），最终返回 ``top_k``。
"""

import asyncio
import inspect
import math
from typing import Any, Dict, List, Optional, Tuple

from ..core import get_logger
from .models import MemorySearchResult

logger = get_logger("l2_memory.reranker")

# 单条候选送入 rerank 的最大字符数，避免超长记忆触发 Provider 长度限制。
MAX_DOC_CHARS = 2000


class MemoryReranker:
    """调用宿主 Rerank Provider 对记忆候选重排序。

    Args:
        context: AstrBot Context；可为 None（视为无可用 Provider）。
    """

    def __init__(self, context: Any = None):
        self._context = context

    # ------------------------------------------------------------------
    # Provider 发现
    # ------------------------------------------------------------------

    @staticmethod
    def provider_id(provider: Any) -> str:
        """尽量取到 Provider 的稳定 ID（用于配置/日志）。"""
        try:
            config = getattr(provider, "provider_config", None)
            if isinstance(config, dict) and config.get("id"):
                return str(config["id"])
        except Exception:
            pass
        try:
            meta = getattr(provider, "meta", None)
            if callable(meta):
                meta_value = meta()
                pid = getattr(meta_value, "id", None)
                if pid:
                    return str(pid)
        except Exception:
            pass
        return ""

    def _current_instance(self, listed: Any) -> Any:
        """把 Provider 列表里的旧实例解析为 inst_map 中的当前实例。"""
        pid = self.provider_id(listed)
        if not pid:
            return listed
        try:
            manager = getattr(self._context, "provider_manager", None)
            inst_map = getattr(manager, "inst_map", None)
            if isinstance(inst_map, dict):
                current = inst_map.get(pid)
                if current is not None:
                    return current
        except Exception:
            pass
        return listed

    def _all_providers(self) -> List[Any]:
        """列出当前可用的 Rerank Provider（兼容不同宿主暴露方式）。"""
        candidates: List[Any] = []
        try:
            getter = getattr(self._context, "get_all_rerank_providers", None)
            if callable(getter):
                listed = getter() or []
                candidates.extend(self._current_instance(p) for p in listed)
        except Exception as exc:
            logger.debug(f"获取 Rerank Provider 列表失败：{exc}")

        if not candidates:
            try:
                manager = getattr(self._context, "provider_manager", None)
                listed = getattr(manager, "rerank_provider_insts", None) or []
                candidates.extend(self._current_instance(p) for p in listed)
                if not candidates:
                    inst_map = getattr(manager, "inst_map", None)
                    if isinstance(inst_map, dict):
                        candidates.extend(
                            p
                            for p in inst_map.values()
                            if callable(getattr(p, "rerank", None))
                        )
            except Exception as exc:
                logger.debug(f"回退读取 Rerank Provider 失败：{exc}")

        return [
            p
            for p in candidates
            if p is not None and callable(getattr(p, "rerank", None))
        ]

    def _find_by_id(self, provider_id: str) -> Optional[Any]:
        try:
            getter = getattr(self._context, "get_provider_by_id", None)
            if callable(getter):
                provider = getter(provider_id)
                if inspect.isawaitable(provider):
                    provider.close()
                elif provider is not None and callable(
                    getattr(provider, "rerank", None)
                ):
                    return provider
            manager = getattr(self._context, "provider_manager", None)
            inst_map = getattr(manager, "inst_map", None)
            if isinstance(inst_map, dict):
                provider = inst_map.get(provider_id)
                if provider is not None and callable(
                    getattr(provider, "rerank", None)
                ):
                    return provider
        except Exception as exc:
            logger.debug(f"按 ID 获取 Rerank Provider 失败：{exc}")
        return None

    def resolve_provider(
        self, configured_id: str = ""
    ) -> Tuple[Optional[Any], str, str]:
        """解析要使用的 Rerank Provider。

        Returns:
            ``(provider, provider_id, error)``；无可用的 provider 时 error 非空。
        """
        provider_id = str(configured_id or "").strip()
        if provider_id:
            provider = self._find_by_id(provider_id)
            if provider is None:
                return (
                    None,
                    provider_id,
                    f"配置的 Rerank Provider 不可用：{provider_id}",
                )
            return provider, provider_id, ""

        providers = self._all_providers()
        if not providers:
            return None, "", "未配置可用的 Rerank Provider"
        provider = providers[0]
        return provider, self.provider_id(provider), ""

    # ------------------------------------------------------------------
    # 重排序
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_result(item: Any) -> Tuple[Optional[int], Optional[float]]:
        """兼容对象/字典两种 RerankResult 形状。"""
        if isinstance(item, dict):
            idx = item.get("index")
            score = item.get("relevance_score", item.get("score"))
        else:
            idx = getattr(item, "index", None)
            score = getattr(item, "relevance_score", None)
        if isinstance(idx, bool) or not isinstance(idx, int):
            return None, None
        try:
            score_value = float(score)
        except (TypeError, ValueError):
            return None, None
        if not math.isfinite(score_value):
            return None, None
        return idx, score_value

    async def rerank(
        self,
        query: str,
        candidates: List[MemorySearchResult],
        top_k: int,
        *,
        provider_id: str = "",
        timeout_ms: int = 2500,
        score_threshold: float = 0.0,
    ) -> Tuple[List[MemorySearchResult], Dict[str, Any]]:
        """重排候选；任何失败都返回原融合顺序的 ``top_k``。

        Args:
            query: 检索查询。
            candidates: 已融合排序的候选（长度可大于 top_k）。
            top_k: 最终返回条数。
            provider_id: 配置的 Rerank Provider ID；空则取第一个可用实例。
            timeout_ms: 重排序调用超时（毫秒）。
            score_threshold: 0 表示不过滤；>0 时过滤低于该重排序分数的结果。

        Returns:
            ``(results, meta)``；meta 用于调试与日志。
        """
        top_k = max(1, int(top_k))
        fallback = candidates[:top_k]
        meta: Dict[str, Any] = {
            "enabled": True,
            "candidates": len(candidates),
            "top_k": top_k,
            "status": "skipped",
            "provider_id": str(provider_id or "").strip(),
        }
        if not candidates:
            meta["status"] = "empty"
            return fallback, meta

        provider, resolved_id, error = self.resolve_provider(provider_id)
        meta["provider_id"] = resolved_id or meta["provider_id"]
        if provider is None:
            meta["status"] = "unavailable"
            meta["error"] = error
            logger.debug(f"L2 重排序跳过：{error}")
            return fallback, meta

        documents = [
            str(candidate.entry.content or "")[:MAX_DOC_CHARS]
            for candidate in candidates
        ]
        try:
            timeout_sec = max(0.1, float(timeout_ms) / 1000.0)
            raw_results = await asyncio.wait_for(
                provider.rerank(query=query, documents=documents),
                timeout=timeout_sec,
            )
        except asyncio.TimeoutError:
            meta["status"] = "timeout"
            meta["error"] = f"Rerank 超时（{timeout_ms}ms）"
            logger.warning(
                f"L2 重排序超时，回退 RRF 顺序（provider={meta['provider_id']}）"
            )
            return fallback, meta
        except Exception as exc:
            meta["status"] = "error"
            meta["error"] = f"{type(exc).__name__}: {exc}"
            logger.warning(
                f"L2 重排序失败，回退 RRF 顺序（provider={meta['provider_id']}）：{exc}"
            )
            return fallback, meta

        scored: List[Tuple[float, int]] = []
        seen = set()
        for item in raw_results or []:
            idx, score = self._extract_result(item)
            if idx is None or idx < 0 or idx >= len(candidates) or idx in seen:
                continue
            seen.add(idx)
            scored.append((score, idx))

        if not scored:
            meta["status"] = "empty"
            logger.warning(
                f"L2 重排序返回空/无效结果，回退 RRF 顺序（provider={meta['provider_id']}）"
            )
            return fallback, meta

        scored.sort(key=lambda pair: pair[0], reverse=True)
        threshold = float(score_threshold or 0.0)
        results: List[MemorySearchResult] = []
        used = set()
        for score, idx in scored:
            if threshold > 0 and score < threshold:
                continue
            original = candidates[idx]
            results.append(
                MemorySearchResult(
                    entry=original.entry,
                    score=score,
                    distance=1.0 - score,
                )
            )
            used.add(idx)

        # Provider 可能只返回 top_n 子集；未返回的候选按 RRF 顺序补齐，
        # 但设置了分数阈值时尊重阈值，不强行补齐低分结果。
        if threshold <= 0:
            for idx, candidate in enumerate(candidates):
                if len(results) >= top_k:
                    break
                if idx not in used:
                    results.append(candidate)

        meta["status"] = "ok"
        meta["returned"] = min(len(results), top_k)
        meta["threshold"] = threshold
        meta["best_score"] = scored[0][0]
        meta["worst_score"] = scored[-1][0]
        if threshold > 0:
            meta["below_threshold"] = len(scored) - len(results)
        return results[:top_k], meta
