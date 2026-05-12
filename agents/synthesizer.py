"""Agent C — Synthesizer: produces a balanced academic review.

Operates without tools — it integrates the Researcher's facts and the Critic's
analysis into a cohesive literature review.
"""

from openai import OpenAI

from agents.base import AgentResult, BaseAgent, ContentDeltaCallback, ToolCallCallback

SYSTEM_PROMPT = """\
你是一位专业的学术综述撰写者。你的任务是综合资料搜集员和批判审查员的输出，
撰写一篇严谨的学术综述。

## 输出格式（Markdown）

## 核心发现
[基于文献的主要发现，保留来源标注]

## 分析与讨论
[深入分析，结合批判性思考]

## 局限性与展望
[当前研究的局限性和未来方向]

## 结论
[简洁明确的结论]

## 要求
- 使用规范学术语言
- 保留所有来源引用标注
- 对证据不足的结论明确标注不确定性
- 保持客观平衡
"""


class SynthesizerAgent:
    def __init__(self, client: OpenAI, model: str) -> None:
        self._agent = BaseAgent(
            client=client,
            model=model,
            system_prompt=SYSTEM_PROMPT,
        )

    def run(
        self,
        question: str,
        researcher_output: str,
        critic_output: str,
        on_tool_call: ToolCallCallback | None = None,
        on_content_delta: ContentDeltaCallback | None = None,
    ) -> AgentResult:
        prompt = (
            f"**用户问题：**{question}\n\n"
            f"--- 资料搜集员的输出 ---\n{researcher_output}\n\n"
            f"--- 批判审查员的输出 ---\n{critic_output}\n\n"
            f"请综合以上分析，撰写一篇客观、严谨的学术综述。"
        )
        return self._agent.run(
            prompt, on_tool_call=on_tool_call, on_content_delta=on_content_delta
        )
