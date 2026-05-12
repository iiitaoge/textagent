"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Menu, Send } from "lucide-react";
import { Sidebar } from "@/components/Sidebar";
import { ChatMessage } from "@/components/ChatMessage";
import { AgentPipeline } from "@/components/AgentPipeline";
import type { AgentStep, AppStatus, Message, SSEEvent } from "@/lib/types";
import { BACKEND } from "@/lib/api";

const EMPTY_STATUS: AppStatus = {
  configured: false,
  model: "gpt-4",
  has_documents: false,
  document_count: 0,
};

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isRunning, setIsRunning] = useState(false);
  const [steps, setSteps] = useState<AgentStep[]>([]);
  const [status, setStatus] = useState<AppStatus>(EMPTY_STATUS);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);
  const chatBoxRef = useRef<HTMLDivElement>(null);
  const userAtBottom = useRef(true);
  const runningRef = useRef(false);

  const fetchStatus = useCallback(async () => {
    try {
      const r = await fetch(`${BACKEND}/api/config/status`);
      if (r.ok) setStatus(await r.json());
    } catch {
      /* backend offline */
    }
  }, []);

  useEffect(() => {
    fetchStatus();
    fetch(`${BACKEND}/api/history`)
      .then((r) => (r.ok ? r.json() : { messages: [] }))
      .then((d) =>
        setMessages(
          d.messages.map(
            (m: { role: string; content: string; steps?: AgentStep[] }, i: number) => ({
              id: `h-${i}`,
              role: m.role as "user" | "assistant",
              content: m.content,
              ...(m.steps ? { steps: m.steps } : {}),
            }),
          ),
        ),
      )
      .catch(() => {});
  }, [fetchStatus]);

  const handleChatScroll = useCallback(() => {
    const el = chatBoxRef.current;
    if (!el) return;
    userAtBottom.current =
      el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  }, []);

  useEffect(() => {
    if (userAtBottom.current) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, steps]);

  /* ── SSE event handler (inline, captures local var) ── */

  const handleSend = useCallback(async () => {
    const q = input.trim();
    if (!q || runningRef.current) return;

    runningRef.current = true;
    setInput("");
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: "user", content: q },
    ]);
    setIsRunning(true);
    setSteps([]);

    let pipelineResult: string | null = null;
    let receivedDone = false;
    const collected: AgentStep[] = [];

    const pushStep = (step: AgentStep) => {
      collected.push(step);
      setSteps([...collected]);
    };
    const patchLast = (patch: Partial<AgentStep> | ((s: AgentStep) => Partial<AgentStep>)) => {
      const last = collected[collected.length - 1];
      if (!last) return;
      const updates = typeof patch === "function" ? patch(last) : patch;
      collected[collected.length - 1] = { ...last, ...updates };
      setSteps([...collected]);
    };

    try {
      const res = await fetch(`${BACKEND}/api/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "请求失败" }));
        setMessages((prev) => [
          ...prev,
          { id: `e-${Date.now()}`, role: "assistant", content: `⚠️ ${err.detail}` },
        ]);
        return;
      }

      const reader = res.body?.getReader();
      if (!reader) {
        setMessages((prev) => [
          ...prev,
          { id: `e-${Date.now()}`, role: "assistant", content: "⚠️ 无法读取响应流" },
        ]);
        return;
      }

      const decoder = new TextDecoder();
      let buf = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });

        const lines = buf.split("\n");
        buf = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          let ev: SSEEvent;
          try {
            ev = JSON.parse(line.slice(6));
          } catch {
            continue;
          }

          switch (ev.type) {
            case "agent_start":
              pushStep({
                agent: ev.agent!,
                label: ev.label!,
                status: "running",
                content: "",
                toolCalls: [],
              });
              break;

            case "content_delta":
              patchLast((s) => ({ content: s.content + (ev.content ?? "") }));
              break;

            case "tool_call":
              patchLast((s) => ({
                content: "",
                toolCalls: [
                  ...s.toolCalls,
                  { tool: ev.tool!, args: ev.args ?? {}, result: ev.result ?? "" },
                ],
              }));
              break;

            case "agent_complete":
              patchLast((s) => ({
                status: "complete" as const,
                label: s.label
                  .replace("正在搜索文献…", "搜索完成")
                  .replace("正在验证…", "验证完成")
                  .replace("正在生成…", "生成完成")
                  .replace(/补充检索 ·/, "补充完成 ·"),
                toolCallCount: ev.tool_calls,
                iterations: ev.iterations,
              }));
              break;

            case "agent_error":
              patchLast({ status: "error", content: ev.error ?? "未知错误" });
              break;

            case "info":
              pushStep({
                agent: "info",
                label: ev.message!,
                status: "complete",
                content: "",
                toolCalls: [],
              });
              break;

            case "result":
              pipelineResult = ev.content ?? null;
              break;

            case "done":
              receivedDone = true;
              if (pipelineResult != null) {
                setMessages((prev) => [
                  ...prev,
                  {
                    id: `a-${Date.now()}`,
                    role: "assistant",
                    content: pipelineResult!,
                    steps: [...collected],
                  },
                ]);
              }
              setSteps([]);
              fetchStatus();
              break;

            case "error":
              setMessages((prev) => [
                ...prev,
                {
                  id: `e-${Date.now()}`,
                  role: "assistant",
                  content: `⚠️ ${ev.message ?? "内部错误"}`,
                },
              ]);
              break;
          }
        }
      }

      if (!receivedDone) {
        setMessages((prev) => [
          ...prev,
          {
            id: `e-${Date.now()}`,
            role: "assistant",
            content: "⚠️ 连接中断，Agent 管道未完成。可能是后端重启或网络波动，请重试。",
            ...(collected.length > 0 ? { steps: [...collected] } : {}),
          },
        ]);
        setSteps([]);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: "assistant",
          content: "⚠️ 网络错误，请检查后端是否运行。",
          ...(collected.length > 0 ? { steps: [...collected] } : {}),
        },
      ]);
      setSteps([]);
    } finally {
      setIsRunning(false);
      runningRef.current = false;
    }
  }, [input, fetchStatus]);

  const canSend =
    !isRunning && !!input.trim() && status.configured && status.has_documents;

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Sidebar */}
      <Sidebar
        open={sidebarOpen}
        onToggle={() => setSidebarOpen(false)}
        status={status}
        onStatusChange={fetchStatus}
      />

      {/* Main */}
      <main className="flex-1 flex flex-col min-w-0">
        {/* Header */}
        <header className="shrink-0 flex items-center gap-3 border-b border-white/[0.06] px-5 py-3">
          {!sidebarOpen && (
            <button
              onClick={() => setSidebarOpen(true)}
              className="p-1.5 rounded-md hover:bg-white/[0.06] transition-colors"
            >
              <Menu className="w-5 h-5" />
            </button>
          )}
          <h1 className="text-lg font-semibold tracking-tight">
            📚 学术文献智能审查系统
          </h1>
          <span className="hidden sm:inline text-xs text-[#8b949e]">
            ReAct Agents · Tool Calling · Feedback Loop
          </span>
        </header>

        {/* Chat area */}
        <div
          ref={chatBoxRef}
          onScroll={handleChatScroll}
          className="flex-1 overflow-y-auto"
        >
          <div className="max-w-4xl mx-auto px-5 py-6 space-y-5">
            {messages.length === 0 && !isRunning && (
              <div className="flex items-center justify-center min-h-[60vh] text-[#8b949e]">
                <div className="text-center space-y-3">
                  <p className="text-5xl">📚</p>
                  <p className="text-base">上传 PDF 文献，然后提问开始分析</p>
                  <p className="text-sm opacity-60">
                    支持多轮对话 · 三 Agent 协作 · 自动检索验证
                  </p>
                </div>
              </div>
            )}

            {messages.map((m) => (
              <ChatMessage key={m.id} message={m} />
            ))}

            {isRunning && steps.length > 0 && <AgentPipeline steps={steps} />}

            <div ref={bottomRef} />
          </div>
        </div>

        {/* Input bar */}
        <div className="shrink-0 border-t border-white/[0.06] px-5 py-3">
          <div className="max-w-4xl mx-auto flex gap-2">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && canSend) {
                  e.preventDefault();
                  handleSend();
                }
              }}
              placeholder={
                !status.configured
                  ? "请先在侧边栏配置 API Key…"
                  : !status.has_documents
                    ? "请先上传 PDF 文献…"
                    : "请输入您的问题…"
              }
              disabled={isRunning || !status.configured || !status.has_documents}
              className="flex-1 bg-surface border border-white/[0.08] rounded-lg px-4 py-2.5
                         text-sm placeholder:text-[#484f58]
                         focus:outline-none focus:border-primary/50 focus:ring-1 focus:ring-primary/30
                         disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            />
            <button
              onClick={handleSend}
              disabled={!canSend}
              className="shrink-0 bg-primary/90 hover:bg-primary text-white rounded-lg px-4 py-2.5
                         disabled:opacity-30 disabled:cursor-not-allowed
                         transition-colors"
            >
              <Send className="w-4 h-4" />
            </button>
          </div>
        </div>
      </main>
    </div>
  );
}
