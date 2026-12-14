from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING
from xml.sax.saxutils import quoteattr

from astrbot.api import logger

from ..utils.token_counter import get_cached_encoder
from .config import ConfigManager
from .state import StateManager

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent

_RE_DIGITS_ONLY = re.compile(r"[\d\s]+")
_RE_NONALNUM_ONLY = re.compile(r"[\W_]+")


@dataclass
class WindowMessage:
    sender_id: str
    sender_name: str
    content: str
    timestamp: float


class Gatekeeper:
    def __init__(self, config: ConfigManager, state: StateManager) -> None:
        self._config = config
        self._state = state

    def should_process(self, event: AstrMessageEvent) -> bool:
        message_str = event.message_str
        if not message_str:
            return False
        if message_str.startswith("/"):
            return False
        if self._state.is_muted():
            return False
        if event.is_private_chat():
            return self._allow_private(event)
        group_id = event.get_group_id()
        if not self._state.is_whitelisted(group_id):
            return False
        return True

    def _allow_private(self, event: AstrMessageEvent) -> bool:
        """私聊放行：需显式开启开关，且发送者在私聊白名单内。"""
        if not self._config.private_enabled:
            return False
        allowed = set(self._config.private_whitelist)
        if not allowed:
            return False
        sender_id = str(event.get_sender_id() or "").strip()
        return bool(sender_id) and sender_id in allowed

    def quality_score(self, text: str) -> float:
        if not text or not text.strip():
            return 0.0
        stripped = text.strip()
        if _RE_DIGITS_ONLY.fullmatch(stripped):
            return 0.1
        if len(stripped) <= 2:
            return 0.2
        if _RE_NONALNUM_ONLY.fullmatch(stripped):
            return 0.1
        # str.isalnum() 对 CJK 字符同样返回 True，无需额外的区间判断
        alpha_count = sum(1 for c in stripped if c.isalnum())
        ratio = alpha_count / len(stripped) if stripped else 0
        return min(1.0, ratio)


class SlidingWindow:
    def __init__(self, config: ConfigManager) -> None:
        self._config = config
        self._windows: dict[str, deque[WindowMessage]] = {}

    def _ensure_window(self, group_id: str) -> deque[WindowMessage]:
        if group_id not in self._windows:
            self._windows[group_id] = deque(maxlen=self._config.window_size)
        return self._windows[group_id]

    def append(self, group_id: str, msg: WindowMessage) -> None:
        window = self._ensure_window(group_id)
        window.append(msg)

    def get_messages(self, group_id: str) -> list[WindowMessage]:
        window = self._ensure_window(group_id)
        return list(window)

    def remove_group(self, group_id: str) -> None:
        self._windows.pop(group_id, None)

    def discard_through(self, group_id: str, timestamp: float) -> int:
        """丢弃不晚于 ``timestamp`` 的消息，保留决策调用期间新到达的消息。"""
        window = self._windows.get(group_id)
        if not window:
            return 0

        remaining = [msg for msg in window if msg.timestamp > timestamp]
        removed = len(window) - len(remaining)
        if remaining:
            self._windows[group_id] = deque(
                remaining,
                maxlen=self._config.window_size,
            )
        else:
            self._windows.pop(group_id, None)
        return removed

    def cleanup(self, active_group_ids: set[str]) -> None:
        stale = [gid for gid in self._windows if gid not in active_group_ids]
        for gid in stale:
            self._windows.pop(gid, None)


class ContextPackager:
    def __init__(
        self,
        config: ConfigManager,
        self_id_get: Callable[[], str] | None = None,
    ) -> None:
        self._config = config
        self._self_id_get = self_id_get
        # 不在构造期调用 tiktoken.get_encoding：首次运行它会同步联网下载
        # BPE 文件且没有超时，会阻塞插件初始化/事件循环（审核意见）。
        # main.initialize 已通过 warm_up_encoders_async 在后台线程预热
        # cl100k_base；这里只读预热好的缓存，未就绪时先用字符估算，
        # 预热完成后自动切换为精确计数。
        self._encoding = get_cached_encoder("cl100k_base")

    def _count_tokens(self, text: str) -> int:
        if self._encoding is None:
            # 预热可能在两次调用之间完成：只读缓存，绝不触发下载
            self._encoding = get_cached_encoder("cl100k_base")
        if self._encoding is not None:
            return len(self._encoding.encode(text))
        return max(1, len(text) // 2)

    def package(
        self,
        group_id: str,
        messages: list[WindowMessage],
        motive: str,
    ) -> str:
        self_id = self._self_id_get() if self._self_id_get else ""
        lines: list[str] = []
        token_counts: list[int] = []
        for msg in messages:
            # bot 自身发言统一标记为「我」，避免决策模型把自己的历史发言
            # 误认为第三方群友（曾因硬编码插件名产生"Iris 代答"错觉）
            name = "我" if self_id and msg.sender_id == self_id else msg.sender_name
            line = f"[{name}({msg.sender_id})] {msg.content}"
            tc = self._count_tokens(line)
            lines.append(line)
            token_counts.append(tc)

        total_tokens = sum(token_counts)
        max_tokens = self._config.max_token

        start = 0
        while total_tokens > max_tokens and start < len(lines):
            total_tokens -= token_counts[start]
            start += 1

        context_text = "\n".join(lines[start:])

        escaped_motive = quoteattr(motive)
        header = f"<iris:reply-context motive={escaped_motive}>\n"
        footer = "\n</iris:reply-context>"
        return header + context_text + footer
