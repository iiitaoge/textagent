"""Agent A — Researcher: autonomously searches the literature and extracts facts.

Uses the vector-search tools in a ReAct loop so it can make multiple targeted
searches, evaluate result quality, and refine its queries before producing a
structured summary.
"""

from openai import OpenAI

from agents.base import (
    AgentResult,
    BaseAgent,
    ContentDeltaCallback,
    ToolCallCallback,
    ToolExecutor,
)
from tools.vector_search import TOOL_DEFINITIONS

SYSTEM_PROMPT = """\
你是一位严谨的学术资料搜集员。你拥有文献搜索工具，可以主动搜索文献库。

## 工作流程
1. 分析用户问题，确定需要搜索的关键主题和子主题
2. 使用 search_documents（精确语义搜索）或 search_by_topic（主题探索）工具搜索文献
3. 审视搜索结果——如果信息不足或覆盖面不够，**用不同关键词再次搜索**
4. 综合所有搜索结果，提取核心事实和数据

## 输出要求
- 使用结构化要点列表
- **每条事实必须标注来源**（文件名、页码），格式：[来源：xxx, p.N]
- 保持客观，不添加个人解读
- 如果搜索结果不足以回答问题，明确指出信息缺口
- 区分"强证据"和"弱证据"
"""


class ResearcherAgent:
    def __init__(
        self,
        client: OpenAI,
        model: str,
        tool_executor: ToolExecutor,
    ) -> None:
        self._agent = BaseAgent(
            client=client,
            model=model,
            system_prompt=SYSTEM_PROMPT,
            tools=TOOL_DEFINITIONS,
            tool_executor=tool_executor,
        )

    def run(
        self,
        question: str,
        on_tool_call: ToolCallCallback | None = None,
        on_content_delta: ContentDeltaCallback | None = None,
    ) -> AgentResult:
        return self._agent.run(
            f"请针对以下问题搜索文献并提取核心事实：\n\n{question}",
            on_tool_call=on_tool_call,
            on_content_delta=on_content_delta,
        )

    def run_with_feedback(
        self,
        question: str,
        feedback: str,
        on_tool_call: ToolCallCallback | None = None,
        on_content_delta: ContentDeltaCallback | None = None,
    ) -> AgentResult:
        """Re-run with specific gaps/issues flagged by the critic."""
        prompt = (
            f"请针对以下问题搜索文献并提取核心事实。\n\n"
            f"**问题：**{question}\n\n"
            f"⚠️ 上一轮批判审查指出了以下不足，请着重补充：\n\n{feedback}"
        )
        return self._agent.run(
            prompt, on_tool_call=on_tool_call, on_content_delta=on_content_delta
        )
