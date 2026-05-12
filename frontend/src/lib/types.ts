export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  steps?: AgentStep[];
}

export interface ToolCall {
  tool: string;
  args: Record<string, unknown>;
  result: string;
}

export interface AgentStep {
  agent: string;
  label: string;
  status: "running" | "complete" | "error";
  content: string;
  toolCalls: ToolCall[];
  toolCallCount?: number;
  iterations?: number;
}

export interface SSEEvent {
  type: string;
  agent?: string;
  label?: string;
  content?: string;
  tool?: string;
  args?: Record<string, unknown>;
  result?: string;
  tool_calls?: number;
  iterations?: number;
  error?: string;
  message?: string;
}

export interface AppStatus {
  configured: boolean;
  model: string;
  has_documents: boolean;
  document_count: number;
}

export interface DocumentInfo {
  name: string;
  chunks: number;
}
