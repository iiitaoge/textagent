"""BaseAgent: ReAct-style agent loop powered by OpenAI function calling.

Each iteration the LLM either:
  1. Returns tool_calls  → execute tools, feed results back, loop
  2. Returns text content → done, return as final output

Supports both blocking and streaming modes via the *on_content_delta* callback.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Callable, Optional

from openai import OpenAI

from config import LLM_TEMPERATURE, MAX_AGENT_ITERATIONS, SOFT_LIMIT_TOOL_CALLS

logger = logging.getLogger(__name__)

ToolExecutor = Callable[[str, dict], str]
ToolCallCallback = Callable[[str, dict, str], None]
ContentDeltaCallback = Callable[[str], None]

MAX_TOTAL_MSG_CHARS = 200_000


@dataclass
class AgentResult:
    """Structured result returned by every agent run."""

    output: str = ""
    tool_calls_made: int = 0
    iterations: int = 0
    success: bool = True
    error: Optional[str] = None


class BaseAgent:
    """Agent with a ReAct loop driven by OpenAI function-calling."""

    def __init__(
        self,
        client: OpenAI,
        model: str,
        system_prompt: str,
        tools: list[dict] | None = None,
        tool_executor: ToolExecutor | None = None,
        max_iterations: int = MAX_AGENT_ITERATIONS,
    ) -> None:
        self.client = client
        self.model = model
        self.system_prompt = system_prompt
        self.tools = tools or []
        self.tool_executor = tool_executor
        self.max_iterations = max_iterations

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(
        self,
        user_message: str,
        on_tool_call: ToolCallCallback | None = None,
        on_content_delta: ContentDeltaCallback | None = None,
    ) -> AgentResult:
        """Execute the ReAct loop.

        If *on_content_delta* is provided, the final text response is streamed
        chunk-by-chunk through that callback (tool-call iterations stay blocking).
        """
        messages: list[dict] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_message},
        ]
        tool_calls_count = 0
        nudged = False
        use_tools = bool(self.tools and self.tool_executor)

        for iteration in range(self.max_iterations):
            self._trim_context(messages)

            if (
                not nudged
                and use_tools
                and tool_calls_count >= SOFT_LIMIT_TOOL_CALLS
            ):
                nudged = True
                messages.append({
                    "role": "system",
                    "content": (
                        f"你已经进行了 {tool_calls_count} 次工具调用。"
                        "现有资料应该足够了，请基于已获取的信息直接生成结构化总结，"
                        "不要再进行额外搜索。如果确实还需要关键信息，最多再搜索 1-2 次。"
                    ),
                })

            content, tool_calls = self._call(
                messages, use_tools, on_content_delta
            )

            if content is None and tool_calls is None:
                if use_tools and iteration == 0:
                    logger.warning("Function calling may not be supported; retrying without tools")
                    use_tools = False
                    content, tool_calls = self._call(messages, False, on_content_delta)
                if content is None and tool_calls is None:
                    return AgentResult(
                        iterations=iteration + 1,
                        tool_calls_made=tool_calls_count,
                        success=False,
                        error="LLM 调用失败，请检查 API 配置和模型名称。",
                    )

            if tool_calls and self.tool_executor:
                msg_dict: dict = {"role": "assistant", "content": content or ""}
                msg_dict["tool_calls"] = tool_calls
                messages.append(msg_dict)
                for tc in tool_calls:
                    tool_calls_count += 1
                    args = self._parse_args(tc["function"]["arguments"])
                    result = self.tool_executor(tc["function"]["name"], args)
                    if on_tool_call:
                        on_tool_call(tc["function"]["name"], args, result)
                    messages.append(
                        {"role": "tool", "tool_call_id": tc["id"], "content": result}
                    )

                if tool_calls_count >= self.max_iterations:
                    messages.append({
                        "role": "system",
                        "content": "已达到工具调用上限，请立即基于所有已获取的资料生成最终总结。",
                    })
                    final_content, _ = self._call(messages, False, on_content_delta)
                    return AgentResult(
                        output=final_content or "",
                        tool_calls_made=tool_calls_count,
                        iterations=iteration + 2,
                        success=True,
                    )

                continue

            return AgentResult(
                output=content or "",
                tool_calls_made=tool_calls_count,
                iterations=iteration + 1,
                success=True,
            )

        return AgentResult(
            tool_calls_made=tool_calls_count,
            iterations=self.max_iterations,
            success=False,
            error=f"达到最大迭代次数 ({self.max_iterations})，Agent 未能完成任务。",
        )

    # ------------------------------------------------------------------
    # LLM call layer (sync / streaming)
    # ------------------------------------------------------------------

    def _call(self, messages, use_tools, on_content_delta=None):
        """Unified call: delegates to streaming or sync path.

        Returns ``(content: str | None, tool_calls: list | None)``.
        ``(None, None)`` signals a failure.
        """
        if on_content_delta:
            result = self._call_stream(messages, use_tools, on_content_delta)
            if result != (None, None):
                return result
            logger.info("Streaming unavailable, falling back to sync")
        return self._call_sync(messages, use_tools)

    def _call_sync(self, messages, use_tools):
        kwargs = self._base_kwargs(messages, use_tools)
        try:
            resp = self.client.chat.completions.create(**kwargs)
        except Exception as e:
            logger.error("LLM call failed: %s", e)
            return None, None

        msg = resp.choices[0].message
        content = msg.content or ""
        tool_calls = (
            [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ]
            if msg.tool_calls
            else None
        )
        return content, tool_calls

    def _call_stream(self, messages, use_tools, on_content_delta):
        kwargs = self._base_kwargs(messages, use_tools)
        kwargs["stream"] = True
        try:
            stream = self.client.chat.completions.create(**kwargs)
        except Exception as e:
            logger.error("LLM stream failed: %s", e)
            return None, None

        content_parts: list[str] = []
        tc_map: dict[int, dict] = {}

        try:
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta.content:
                    content_parts.append(delta.content)
                    on_content_delta(delta.content)
                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        idx = tc.index
                        if idx not in tc_map:
                            tc_map[idx] = {"id": "", "name": "", "arguments": ""}
                        if tc.id:
                            tc_map[idx]["id"] = tc.id
                        if tc.function:
                            if tc.function.name:
                                tc_map[idx]["name"] = tc.function.name
                            if tc.function.arguments:
                                tc_map[idx]["arguments"] += tc.function.arguments
        except Exception as e:
            logger.error("Stream interrupted: %s", e)
            if not content_parts and not tc_map:
                return None, None

        content = "".join(content_parts)
        tool_calls = (
            [
                {
                    "id": v["id"],
                    "type": "function",
                    "function": {"name": v["name"], "arguments": v["arguments"]},
                }
                for _, v in sorted(tc_map.items())
            ]
            if tc_map
            else None
        )
        return content, tool_calls

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _base_kwargs(self, messages, use_tools) -> dict:
        kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": LLM_TEMPERATURE,
        }
        if use_tools:
            kwargs["tools"] = self.tools
            kwargs["tool_choice"] = "auto"
        return kwargs

    @staticmethod
    def _trim_context(messages: list[dict]) -> None:
        """Truncate old tool results if total message size grows too large."""
        total = sum(len(m.get("content") or "") for m in messages)
        if total <= MAX_TOTAL_MSG_CHARS:
            return
        for msg in messages:
            if msg.get("role") == "tool" and len(msg.get("content", "")) > 1500:
                msg["content"] = msg["content"][:1500] + "\n\n[已截断以节省上下文空间]"

    @staticmethod
    def _parse_args(raw: str) -> dict:
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return {}
