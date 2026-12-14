"""ContextPackager 不得在构造期同步下载 tiktoken 编码器（市场审核回归）。

审核意见：
    cerebra/proactive/perception.py:131 - ContextPackager.__init__ 同步调用
    tiktoken.get_encoding，首次运行会同步联网下载 BPE 文件且无超时，阻塞插件
    初始化/事件循环；应改为后台线程预热（复用 warm_up_encoders_async）或
    移到异步 initialize 中执行。

修复：构造期只读 token_counter 预热好的缓存（get_cached_encoder，不触发下载），
未预热时退化为字符估算，后台预热完成后自动使用精确计数。
"""

from types import SimpleNamespace

from astrbot_plugin_cerebra.cerebra.proactive import perception
from astrbot_plugin_cerebra.cerebra.utils import token_counter


class _DummyConfig:
    max_token = 1000


class _FakeEncoder:
    def __init__(self):
        self.calls = []

    def encode(self, text: str):
        self.calls.append(text)
        # 返回一个可预测的长度，便于区分「精确」与「字符估算」
        return [0] * (len(text) + 100)


def test_context_packager_init_does_not_call_tiktoken(monkeypatch):
    """构造 ContextPackager 不能调用 tiktoken.get_encoding（可能同步联网下载）。"""
    import tiktoken

    def _boom(name):
        raise AssertionError("构造期不应调用 tiktoken.get_encoding")

    monkeypatch.setattr(tiktoken, "get_encoding", _boom)
    monkeypatch.setattr(
        perception, "get_cached_encoder", lambda name="cl100k_base": None
    )

    packager = perception.ContextPackager(_DummyConfig())
    assert packager._encoding is None


def test_context_packager_degrades_to_char_estimate_before_warmup(monkeypatch):
    monkeypatch.setattr(
        perception, "get_cached_encoder", lambda name="cl100k_base": None
    )
    packager = perception.ContextPackager(_DummyConfig())

    text = "abcdefghij"  # 10 chars → len//2
    assert packager._count_tokens(text) == 5


def test_context_packager_picks_up_warmed_encoder_lazily(monkeypatch):
    """预热完成后，下一次 _count_tokens 应自动用上缓存里的编码器。"""
    enc = _FakeEncoder()
    cache = {}

    def _fake_cached(name="cl100k_base"):
        return cache.get(name)

    monkeypatch.setattr(perception, "get_cached_encoder", _fake_cached)
    packager = perception.ContextPackager(_DummyConfig())

    # 预热前：字符估算
    assert packager._count_tokens("abcdefghij") == 5

    # 后台预热完成，编码器进入缓存
    cache["cl100k_base"] = enc

    # 下一次计数：精确模式（len+100）
    assert packager._count_tokens("abcdefghij") == 110
    assert packager._encoding is enc


def test_token_counter_get_cached_encoder_never_downloads(monkeypatch):
    calls = []
    fake = SimpleNamespace(get_encoding=lambda name: calls.append(name))
    monkeypatch.setattr(token_counter, "tiktoken", fake)
    monkeypatch.setattr(token_counter, "_encoder_cache", {})

    assert token_counter.get_cached_encoder("cl100k_base") is None
    assert calls == [], "get_cached_encoder 不得触发 tiktoken.get_encoding"

    enc = object()
    token_counter._encoder_cache["cl100k_base"] = enc
    assert token_counter.get_cached_encoder("cl100k_base") is enc
    assert calls == []


def test_perception_no_longer_imports_tiktoken():
    """构造期/模块导入期都不应直接依赖 tiktoken 顶层模块。"""
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[2]
        / "cerebra"
        / "proactive"
        / "perception.py"
    ).read_text(encoding="utf-8")
    assert "import tiktoken" not in source
    assert "tiktoken.get_encoding(" not in source
