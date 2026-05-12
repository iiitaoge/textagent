"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  User,
  XCircle,
} from "lucide-react";
import type { AgentStep, Message, ToolCall } from "@/lib/types";

const AGENT_META: Record<string, { icon: string }> = {
  researcher: { icon: "🔬" },
  critic: { icon: "🧐" },
  synthesizer: { icon: "📝" },
  info: { icon: "ℹ️" },
};

/* ── Completed pipeline summary (embedded in message) ── */

function ToolCallItem({ index, call }: { index: number; call: ToolCall }) {
  const [open, setOpen] = useState(false);
  const argsStr = Object.entries(call.args)
    .map(([k, v]) => `${k}="${v}"`)
    .join(", ");
  return (
    <div className="rounded bg-black/20 border border-white/[0.04] text-[11px] font-mono mt-1.5 overflow-hidden">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center gap-1.5 px-2.5 py-1.5 hover:bg-white/[0.02] text-left"
      >
        {open ? <ChevronDown className="w-3 h-3 text-[#6e7681]" /> : <ChevronRight className="w-3 h-3 text-[#6e7681]" />}
        <span className="text-[#6e7681]">#{index}</span>
        <span className="text-primary font-semibold">{call.tool}</span>
        <span className="text-[#8b949e] truncate">({argsStr})</span>
      </button>
      {open && (
        <div className="px-2.5 pb-2 pt-1 border-t border-white/[0.04] text-[#8b949e] whitespace-pre-wrap break-words leading-relaxed max-h-40 overflow-y-auto">
          {call.result}
        </div>
      )}
    </div>
  );
}

function StepCard({ step }: { step: AgentStep }) {
  const [open, setOpen] = useState(false);
  const meta = AGENT_META[step.agent] ?? AGENT_META.info;

  if (step.agent === "info") {
    return (
      <div className="flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] text-[#8b949e]">
        <span>ℹ️</span>
        <span>{step.label}</span>
      </div>
    );
  }

  const stats =
    step.toolCallCount != null
      ? `${step.toolCallCount} 次调用 · ${step.iterations ?? 1} 轮`
      : null;

  return (
    <div className="rounded-md bg-[#0d1117] border border-white/[0.04] overflow-hidden">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center gap-2 px-3 py-2 hover:bg-white/[0.02] text-left text-xs"
      >
        <span>{meta.icon}</span>
        <span className="flex-1 font-medium truncate">{step.label}</span>
        {stats && <span className="text-[10px] text-[#8b949e] shrink-0">{stats}</span>}
        {step.status === "complete" ? (
          <CheckCircle2 className="w-3.5 h-3.5 text-green-400 shrink-0" />
        ) : (
          <XCircle className="w-3.5 h-3.5 text-red-400 shrink-0" />
        )}
      </button>
      {open && (step.content || step.toolCalls.length > 0) && (
        <div className="px-3 pb-2.5 border-t border-white/[0.04]">
          {step.toolCalls.map((tc, i) => (
            <ToolCallItem key={i} index={i + 1} call={tc} />
          ))}
          {step.content && (
            <div className="mt-1.5 text-[11px] text-[#8b949e] whitespace-pre-wrap max-h-60 overflow-y-auto leading-relaxed">
              {step.content}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function PipelineChain({ steps }: { steps: AgentStep[] }) {
  const [expanded, setExpanded] = useState(false);
  const agentSteps = steps.filter((s) => s.agent !== "info");

  return (
    <div className="mb-2">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 text-xs text-[#8b949e] hover:text-[#c9d1d9] transition-colors"
      >
        {expanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
        <span>🔗 Agent 链 · {agentSteps.length} 步</span>
      </button>
      {expanded && (
        <div className="mt-2 space-y-1.5 anim-in">
          {steps.map((s, i) => (
            <StepCard key={i} step={s} />
          ))}
        </div>
      )}
    </div>
  );
}

/* ── Main chat message component ── */

export function ChatMessage({ message }: { message: Message }) {
  const isUser = message.role === "user";

  return (
    <div className={`flex gap-3 anim-in ${isUser ? "flex-row-reverse" : ""}`}>
      {/* Avatar */}
      <div
        className={`shrink-0 w-8 h-8 rounded-lg flex items-center justify-center text-sm
          ${isUser ? "bg-primary/20 text-primary" : "bg-white/[0.06] text-[#8b949e]"}`}
      >
        {isUser ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
      </div>

      {/* Bubble */}
      <div
        className={`max-w-[85%] rounded-xl px-4 py-3 text-sm leading-relaxed
          ${
            isUser
              ? "bg-primary/15 text-[#e6edf3]"
              : "bg-surface border border-white/[0.06]"
          }`}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap">{message.content}</p>
        ) : (
          <>
            {message.steps && message.steps.length > 0 && (
              <PipelineChain steps={message.steps} />
            )}
            <div className="md-body">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {message.content}
              </ReactMarkdown>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
