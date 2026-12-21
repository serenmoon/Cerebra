"""AstrBot 宿主推断后端。

**本文件是 `cerebra` 中唯一允许出现 `astrbot.core.*` 内部导入的地方之一**
（另一处是 `platform/` 适配器）。所有对宿主 Provider 机制的猜测、回退与兼容
都收在这里；业务层只依赖 `InferenceBackend` 协议。

宿主升级若改了 Provider 的内部结构，只需要改这一个文件。
"""

from typing import Any, Dict, List, Optional

from ...core import get_logger
from ..backend import InferenceResult, extract_usage

logger = get_logger("llm.backends.astrbot")


class AstrBotInferenceBackend:
    """用 AstrBot 的 Context 实现推断后端。

    结构上即满足 `InferenceBackend` 协议（Protocol 不需要显式继承），
    因此可以直接传给 `LLMManager`。

    Args:
        context: AstrBot 的 Context 对象。
    """

    def __init__(self, context: Any):
        self._context = context

    # ------------------------------------------------------------------
    # Provider 发现
    # ------------------------------------------------------------------

    def default_provider_id(self) -> Optional[str]:
        """取宿主当前默认对话 Provider 的 ID。"""
        try:
            provider = self._context.get_using_provider()
            if not provider:
                return None
            meta = provider.meta()
            return getattr(meta, "id", None)
        except Exception as exc:
            logger.debug(f"获取默认 Provider 失败：{exc}")
            return None

    def resolve_provider(self, provider_id: str) -> Any:
        """按 ID 取 Provider 实例。

        两条路径：优先公开的 ``get_provider_by_id``，回退到
        ``provider_manager.inst_map``（后者是内部结构，因此整个方法都包在
        try 里，任何异常都降级为 None）。

        Args:
            provider_id: Provider ID。

        Returns:
            Provider 实例，不可用时返回 None。
        """
        try:
            getter = getattr(self._context, "get_provider_by_id", None)
            if callable(getter):
                provider = getter(provider_id)
                if provider:
                    return provider

            provider_manager = getattr(self._context, "provider_manager", None)
            inst_map = getattr(provider_manager, "inst_map", None)
            if isinstance(inst_map, dict):
                return inst_map.get(provider_id)
        except Exception as exc:
            logger.debug(f"获取 Provider 实例失败：{exc}")
        return None

    def provider_kind(self, provider_id: str) -> str:
        """区分宿主 Provider 类型：``chat`` / ``decision`` / ``unknown``。

        判断模型（AstrBot「判断」分类）实现 ``ask`` 而不实现 ``text_chat``；
        普通对话 Provider 相反。这里只做 duck typing，不依赖宿主类型导入。
        """
        provider = self.resolve_provider(provider_id)
        if provider is None:
            return "unknown"
        has_ask = callable(getattr(provider, "ask", None))
        has_chat = callable(getattr(provider, "text_chat", None))
        if has_ask and not has_chat:
            return "decision"
        if has_chat:
            return "chat"
        return "unknown"

    async def ask_decision(
        self,
        *,
        provider_id: str,
        questions: Dict[str, Any],
        state: Any = None,
    ) -> Dict[str, Any]:
        """调用宿主「判断」Provider（DecisionProvider）并归一化答案。

        宿主决策协议只返回 choice / boolean / score 三类结构化答案；
        本方法在宿主接触面内完成问题对象构造与结果转换，Cerebra 的业务层
        仍只看到普通 dict。
        """
        try:
            from astrbot.core.provider.entities import (
                DecisionBooleanQuestion,
                DecisionChoiceQuestion,
                DecisionScoreQuestion,
            )
        except Exception as exc:
            raise RuntimeError(f"当前 AstrBot 不支持判断 Provider：{exc}") from exc

        provider = self.resolve_provider(provider_id)
        if provider is None or not callable(getattr(provider, "ask", None)):
            raise RuntimeError(f"判断模型 Provider 不可用：{provider_id}")

        typed: Dict[str, Any] = {}
        for head, spec in (questions or {}).items():
            instructions = str((spec or {}).get("instructions") or "").strip()
            kind = str((spec or {}).get("type") or "").strip().lower()
            if not instructions:
                raise ValueError(f"判断问题 {head} 缺少 instructions")
            if kind == "choice":
                criteria = (spec or {}).get("criteria") or {}
                if not isinstance(criteria, dict):
                    raise ValueError(f"判断问题 {head} 的 criteria 必须是映射")
                typed[head] = DecisionChoiceQuestion(
                    instructions=instructions,
                    criteria={str(k): str(v) for k, v in criteria.items()},
                )
            elif kind == "boolean":
                criteria = (spec or {}).get("criteria")
                if criteria is not None and not isinstance(criteria, dict):
                    raise ValueError(f"判断问题 {head} 的 criteria 必须是映射")
                typed[head] = DecisionBooleanQuestion(
                    instructions=instructions, criteria=criteria
                )
            elif kind == "score":
                criteria = (spec or {}).get("criteria") or []
                if not isinstance(criteria, (list, tuple)):
                    raise ValueError(f"判断问题 {head} 的 criteria 必须是列表")
                typed[head] = DecisionScoreQuestion(
                    instructions=instructions,
                    criteria=[str(item) for item in criteria],
                )
            else:
                raise ValueError(f"不支持的判断问题类型：{kind}")

        raw_answers = await provider.ask(typed, state)
        normalized: Dict[str, Any] = {}
        for head, answer in dict(raw_answers or {}).items():
            if hasattr(answer, "choice"):
                normalized[head] = {
                    "type": "choice",
                    "choice": str(getattr(answer, "choice", "")),
                    "probability": float(getattr(answer, "probability", 0.0) or 0.0),
                    "confidence": float(getattr(answer, "confidence", 0.0) or 0.0),
                    "probabilities": {
                        str(k): float(v)
                        for k, v in dict(
                            getattr(answer, "probabilities", {}) or {}
                        ).items()
                    },
                }
            elif hasattr(answer, "score"):
                normalized[head] = {
                    "type": "score",
                    "score": float(getattr(answer, "score", 0.0) or 0.0),
                    "confidence": float(getattr(answer, "confidence", 0.0) or 0.0),
                    "probabilities": {
                        str(k): float(v)
                        for k, v in dict(
                            getattr(answer, "probabilities", {}) or {}
                        ).items()
                    },
                    "legend": {
                        str(k): str(v)
                        for k, v in dict(getattr(answer, "legend", {}) or {}).items()
                    },
                }
            elif hasattr(answer, "probability"):
                normalized[head] = {
                    "type": "boolean",
                    "probability": float(
                        getattr(answer, "probability", 0.0) or 0.0
                    ),
                }
        return normalized

    # ------------------------------------------------------------------
    # 推断
    # ------------------------------------------------------------------

    async def generate_via_host(
        self,
        *,
        prompt: str,
        contexts: List[Dict[str, Any]],
        provider_id: str,
    ) -> InferenceResult:
        """经宿主 ``llm_generate`` 生成（会触发宿主钩子链）。"""
        response = await self._context.llm_generate(
            chat_provider_id=provider_id,
            prompt=prompt,
            contexts=contexts or [],
        )
        input_tokens, output_tokens = extract_usage(response)
        return InferenceResult(
            text=getattr(response, "completion_text", "") or "",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            provider_id=provider_id,
        )

    async def chat(
        self,
        *,
        prompt: str,
        contexts: List[Dict[str, Any]],
        system_prompt: Optional[str],
        image_urls: Optional[List[str]],
        provider_id: str,
    ) -> InferenceResult:
        """直接调用 Provider（绕过宿主钩子链）。"""
        provider = self.resolve_provider(provider_id)
        if provider is None:
            raise RuntimeError(
                f"Provider 实例不可用：{provider_id}。"
                "请检查 AstrBot 中该 Provider 是否已启用。"
            )

        response = await provider.text_chat(
            prompt=prompt,
            contexts=contexts or [],
            system_prompt=system_prompt,
            image_urls=image_urls,
        )
        input_tokens, output_tokens = extract_usage(response)
        return InferenceResult(
            text=getattr(response, "completion_text", "") or "",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            provider_id=provider_id,
        )


__all__ = ["AstrBotInferenceBackend"]
