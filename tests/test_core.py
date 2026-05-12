"""Unit tests for core logic — no network / LLM calls required.

Run:  python -m pytest tests/ -v
"""

from unittest.mock import MagicMock

import pytest


# ═══════════════════════════════════════════════════════════════════
# Character shingle deduplication (tools/vector_search.py)
# ═══════════════════════════════════════════════════════════════════


class TestCharShingles:
    def test_chinese_text(self):
        from tools.vector_search import _char_shingles

        result = _char_shingles("你好世界测试", n=3)
        assert result == {"你好世", "好世界", "世界测", "界测试"}

    def test_english_text(self):
        from tools.vector_search import _char_shingles

        assert _char_shingles("hello", n=3) == {"hel", "ell", "llo"}

    def test_short_text_below_n(self):
        from tools.vector_search import _char_shingles

        assert _char_shingles("ab", n=3) == {"ab"}

    def test_empty_string(self):
        from tools.vector_search import _char_shingles

        assert _char_shingles("", n=3) == set()

    def test_exact_n_length(self):
        from tools.vector_search import _char_shingles

        assert _char_shingles("abc", n=3) == {"abc"}


class TestDeduplicate:
    @staticmethod
    def _make_doc(content: str):
        doc = MagicMock()
        doc.page_content = content
        return doc

    def test_chinese_near_duplicates_removed(self):
        from tools.vector_search import _deduplicate

        doc1 = self._make_doc("深度学习在自然语言处理中的应用研究进展综述")
        doc2 = self._make_doc("深度学习在自然语言处理中的应用研究进展综述报告")
        doc3 = self._make_doc("计算机视觉领域的最新突破性技术发展方向探索")

        result = _deduplicate([doc1, doc2, doc3])
        assert len(result) == 2
        assert result[0] is doc1
        assert result[1] is doc3

    def test_distinct_chinese_texts_kept(self):
        from tools.vector_search import _deduplicate

        doc1 = self._make_doc("量子计算在密码学中的潜在威胁分析")
        doc2 = self._make_doc("深度强化学习在机器人导航中的最新进展")

        result = _deduplicate([doc1, doc2])
        assert len(result) == 2

    def test_empty_list(self):
        from tools.vector_search import _deduplicate

        assert _deduplicate([]) == []

    def test_single_doc(self):
        from tools.vector_search import _deduplicate

        doc = self._make_doc("单独文档")
        assert _deduplicate([doc]) == [doc]


# ═══════════════════════════════════════════════════════════════════
# NEEDS_REVISION parsing (agents/critic.py)
# ═══════════════════════════════════════════════════════════════════


class TestNeedsRevision:
    def test_true(self):
        from agents.critic import CriticAgent

        assert CriticAgent.needs_revision("analysis done\nNEEDS_REVISION: true")

    def test_false(self):
        from agents.critic import CriticAgent

        assert not CriticAgent.needs_revision("all good\nNEEDS_REVISION: false")

    def test_chinese_colon(self):
        from agents.critic import CriticAgent

        assert CriticAgent.needs_revision("结果\nNEEDS_REVISION：true")

    def test_extra_whitespace(self):
        from agents.critic import CriticAgent

        assert CriticAgent.needs_revision("...\nNEEDS_REVISION:   true")

    def test_case_insensitive(self):
        from agents.critic import CriticAgent

        assert CriticAgent.needs_revision("...\nneeds_revision: True")

    def test_no_marker_defaults_false(self):
        from agents.critic import CriticAgent

        assert not CriticAgent.needs_revision("分析完成，没有标记。")

    def test_embedded_in_multiline(self):
        from agents.critic import CriticAgent

        text = "## 改进建议\n做更多实验\n\nNEEDS_REVISION: true\n"
        assert CriticAgent.needs_revision(text)

    def test_false_case(self):
        from agents.critic import CriticAgent

        assert not CriticAgent.needs_revision("NEEDS_REVISION: FALSE")


# ═══════════════════════════════════════════════════════════════════
# Argument parsing (agents/base.py)
# ═══════════════════════════════════════════════════════════════════


class TestParseArgs:
    def test_valid_json(self):
        from agents.base import BaseAgent

        assert BaseAgent._parse_args('{"query":"test","k":3}') == {
            "query": "test",
            "k": 3,
        }

    def test_invalid_json(self):
        from agents.base import BaseAgent

        assert BaseAgent._parse_args("not json") == {}

    def test_empty_string(self):
        from agents.base import BaseAgent

        assert BaseAgent._parse_args("") == {}

    def test_none(self):
        from agents.base import BaseAgent

        assert BaseAgent._parse_args(None) == {}


# ═══════════════════════════════════════════════════════════════════
# Multi-turn context builder (app.py)
# ═══════════════════════════════════════════════════════════════════


class TestContextBuilder:
    def test_no_history(self):
        from app import _build_contextual_question

        assert _build_contextual_question("问题", []) == "问题"

    def test_with_history(self):
        from app import _build_contextual_question

        history = [
            {"role": "user", "content": "第一个问题"},
            {"role": "assistant", "content": "第一个回答"},
        ]
        result = _build_contextual_question("后续问题", history)
        assert "对话上下文" in result
        assert "第一个问题" in result
        assert "后续问题" in result

    def test_long_history_truncated(self):
        from app import _build_contextual_question

        history = [
            {"role": "user", "content": "x" * 1000},
            {"role": "assistant", "content": "y" * 1000},
            {"role": "user", "content": "z" * 1000},
            {"role": "assistant", "content": "w" * 1000},
        ]
        result = _build_contextual_question("问题", history)
        assert len(result) < 5000


# ═══════════════════════════════════════════════════════════════════
# Tool result formatting (tools/vector_search.py)
# ═══════════════════════════════════════════════════════════════════


class TestFormatResults:
    def test_empty_results(self):
        from tools.vector_search import _format_results

        assert _format_results([]) == "未找到相关内容。"

    def test_results_include_metadata(self):
        from tools.vector_search import _format_results

        doc = MagicMock()
        doc.page_content = "一些文本内容"
        doc.metadata = {"source": "论文.pdf", "page": 3}

        result = _format_results([doc])
        assert "论文.pdf" in result
        assert "第 3 页" in result
        assert "一些文本内容" in result
