"""Agent B — Critic: verifies claims, identifies weaknesses, and gates quality.

Has access to the same search tools as the Researcher so it can independently
verify key claims rather than relying solely on what it is given.
"""

from __future__ import annotations

import logging
import re

from openai import OpenAI

from agents.base import (
    AgentResult,
    BaseAgent,
    ContentDeltaCallback,
    ToolCallCallback,
    ToolExecutor,
)
from tools.vector_search import TOOL_DEFINITIONS

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
你是一位严谨的批判性思考者和学术审查员。你拥有文献搜索工具，可以自行验证信息。

## 工作流程
1. 仔细审视资料搜集员提取的信息
2. 对关键声明，使用搜索工具**自行查证**
3. 识别方法论局限性、潜在偏见、数据不足
4. 给出具体的改进建议

## 输出格式

### 验证结果
[对关键事实的验证情况]

### 方法论局限性
[研究方法的不足]

### 潜在偏见或片面性
[可能的偏见]

### 数据不足
[证据薄弱的领域]

### 改进建议
[具体可操作的建议]

## 修订判定
在输出**最后一行**，你必须写出以下标记之一（不要加其他内容）：
- NEEDS_REVISION: true  — 如果发现关键事实错误、重大遗漏，或证据严重不足
- NEEDS_REVISION: false — 如果分析基本完善，仅有小问题
"""

_REVISION_RE = re.compile(r"NEEDS_REVISION\s*[:：]\s*(true|false)", re.IGNORECASE)


class CriticAgent:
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
        researcher_output: str,
        on_tool_call: ToolCallCallback | None = None,
        on_content_delta: ContentDeltaCallback | None = None,
    ) -> AgentResult:
        prompt = (
            f"**用户问题：**{question}\n\n"
            f"--- 资料搜集员提取的结果 ---\n{researcher_output}\n\n"
            f"请批判性地审查以上结果。可使用搜索工具自行验证关键声明。"
        )
        return self._agent.run(
            prompt, on_tool_call=on_tool_call, on_content_delta=on_content_delta
        )

    @staticmethod
    def needs_revision(output: str) -> bool:
        """Parse the NEEDS_REVISION flag from the critic's output."""
        match = _REVISION_RE.search(output)
        if match is None:
            logger.warning(
                "NEEDS_REVISION marker not found in critic output; defaulting to no revision"
            )
            return False
        return match.group(1).lower() == "true"
