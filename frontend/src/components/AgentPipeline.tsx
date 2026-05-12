"use client";

import { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Info,
  Loader2,
  XCircle,
} from "lucide-react";
import type { AgentStep, ToolCall } from "@/lib/types";

const AGENT_META: Record<string, { icon: string; color: string }> = {
  researcher: { icon: "🔬", color: "text-blue-400" },
  critic: { icon: "🧐", color: "text-amber-400" },
  synthesizer: { icon: "📝", color: "text-emerald-400" },
  info: { icon: "ℹ️", color: "text-[#8b949e]" },
};

function StatusIcon({ status }: { status: AgentStep["status"] }) {
  if (status === "running")
    return <Loader2 className="w-4 h-4 text-primary animate-spin" />;
  if (status === "complete")
    return <CheckCircle2 className="w-4 h-4 text-green-400" />;
  return <XCircle className="w-4 h-4 text-red-400" />;
}

/* ── Tool call entry ── */

function ToolCallEntry({ index, call }: { index: number; call: ToolCall }) {
  const [open, setOpen] = useState(false);
  const argsStr = Object.entries(call.args)
    .map(([k, v]) => `${k}="${v}"`)
    .join(", ");

  return (
    <div className="mt-2 rounded-md bg-black/20 border border-white/[0.04] text-xs font-mono overflow-hidden">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center gap-2 px-3 py-2 hover:bg-white/[0.02] transition-colors text-left"
      >
        {open ? (
          <ChevronDown className="w-3 h-3 text-[#6e7681]" />
        ) : (
          <ChevronRight className="w-3 h-3 text-[#6e7681]" />
        )}
        <span className="text-[#6e7681]">#{index}</span>
        <span className="text-primary font-semibold">{call.tool}</span>
        <span className="text-[#8b949e] truncate">({argsStr})</span>
      </button>
      {open && (
        <div className="px-3 pb-2.5 pt-1 border-t border-white/[0.04] text-[#8b949e] whitespace-pre-wrap break-words leading-relaxed">
          {call.result}
        </div>
      )}
    </div>
  );
}

/* ── Single agent step card ── */

function StepCard({ step }: { step: AgentStep }) {
  const [expanded, setExpanded] = useState(true);
  const meta = AGENT_META[step.agent] ?? AGENT_META.info;

  if (step.agent === "info") {
    return (
      <div className="flex items-center gap-2 px-3 py-2 rounded-md bg-surface/50 text-xs text-[#8b949e] anim-in">
        <Info className="w-3.5 h-3.5 shrink-0" />
        <span>{step.label}</span>
      </div>
    );
  }

  const statsText =
    step.status === "complete" && step.toolCallCount !== undefined
      ? `${step.toolCallCount} 次调用 · ${step.iterations ?? 1} 轮`
      : null;

  return (
    <div className="rounded-lg bg-surface border border-white/[0.06] overflow-hidden anim-in">
      {/* Header */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-2.5 px-4 py-2.5 hover:bg-white/[0.02] transition-colors text-left"
      >
        <span className="text-base leading-none">{meta.icon}</span>
        <span className="flex-1 text-sm font-medium truncate">{step.label}</span>
        {statsText && (
          <span className="text-[10px] text-[#8b949e] shrink-0">{statsText}</span>
        )}
        <StatusIcon status={step.status} />
      </button>

      {/* Body */}
      {expanded && (step.toolCalls.length > 0 || step.content) && (
        <div className="px-4 pb-3 border-t border-white/[0.04]">
          {step.toolCalls.map((tc, i) => (
            <ToolCallEntry key={i} index={i + 1} call={tc} />
          ))}
          {step.content && (
            <p
              className={`mt-2 text-xs leading-relaxed whitespace-pre-wrap ${
                step.status === "error" ? "text-red-400" : "text-[#8b949e]"
              } ${step.status === "running" ? "anim-pulse" : ""}`}
            >
              {step.content}
              {step.status === "running" && (
                <span className="inline-block w-1.5 h-3.5 bg-primary/70 ml-0.5 animate-pulse rounded-sm align-text-bottom" />
              )}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/* ── Pipeline container ── */

export function AgentPipeline({ steps }: { steps: AgentStep[] }) {
  return (
    <div className="space-y-2.5">
      {/* Flow indicator */}
      <div className="flex items-center gap-2 text-xs text-[#8b949e]">
        <span className="inline-block w-1.5 h-1.5 rounded-full bg-primary anim-pulse" />
        管道正在运行…
      </div>

      {steps.map((s, i) => (
        <StepCard key={`${s.agent}-${i}`} step={s} />
      ))}
    </div>
  );
}
