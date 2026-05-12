"""Academic Literature Review System — FastAPI backend.

Endpoints:
  POST   /api/config          – set OpenAI API key / base URL / model
  GET    /api/config/status    – check readiness
  POST   /api/upload           – upload & process PDF files
  GET    /api/documents        – list processed documents
  DELETE /api/documents/{name} – remove a document and rebuild vectorstore
  DELETE /api/documents        – clear entire knowledge base
  POST   /api/ask              – ask a question (SSE streaming pipeline)
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Callable, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openai import OpenAI
from pydantic import BaseModel

from agents import CriticAgent, ResearcherAgent, SynthesizerAgent
from config import MAX_CONTEXT_CHARS, MAX_CONTEXT_TURNS, MAX_FEEDBACK_ROUNDS, MAX_PDF_SIZE_MB
from langchain_core.documents import Document
from tools.vector_search import execute_tool
from utils import (
    clear_vectorstore,
    create_or_update_vectorstore,
    extract_text_from_pdf,
    get_embeddings,
    load_vectorstore,
    rebuild_vectorstore,
    split_text_with_metadata,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ── Global server state ──────────────────────────────────────────


class AppState:
    def __init__(self) -> None:
        self.vectorstore = None
        self.processed_files: list[str] = []
        self.file_documents: dict[str, list[Document]] = {}
        self.chat_history: list[dict] = []
        self.openai_client: Optional[OpenAI] = None
        self.openai_model: str = "gpt-4"


state = AppState()


# ── Lifespan ─────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        embeddings = get_embeddings()
        vs = load_vectorstore(embeddings)
        if vs:
            state.vectorstore = vs
            logger.info("Loaded existing vectorstore from disk")
    except Exception as e:
        logger.warning("Could not load vectorstore on startup: %s", e)
    yield


app = FastAPI(title="学术文献智能审查系统", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / response models ────────────────────────────────────


class ConfigRequest(BaseModel):
    api_key: str
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4"


class AskRequest(BaseModel):
    question: str


# ── Config endpoints ─────────────────────────────────────────────


@app.post("/api/config")
async def configure(req: ConfigRequest):
    state.openai_client = OpenAI(api_key=req.api_key, base_url=req.base_url)
    state.openai_model = req.model
    return {"status": "ok", "model": req.model}


@app.get("/api/config/status")
async def config_status():
    return {
        "configured": state.openai_client is not None,
        "model": state.openai_model,
        "has_documents": state.vectorstore is not None,
        "document_count": len(state.processed_files),
    }


# ── Document endpoints ───────────────────────────────────────────


@app.post("/api/upload")
async def upload_documents(files: list[UploadFile] = File(...)):
    embeddings = get_embeddings()
    results: list[dict] = []
    all_new_docs: list[Document] = []

    for f in files:
        if f.filename in state.processed_files:
            results.append({"name": f.filename, "status": "skipped", "reason": "已存在"})
            continue

        content = await f.read()
        if len(content) > MAX_PDF_SIZE_MB * 1024 * 1024:
            results.append({
                "name": f.filename,
                "status": "error",
                "reason": f"超过 {MAX_PDF_SIZE_MB}MB 限制",
            })
            continue

        pages = extract_text_from_pdf(content)
        if pages:
            docs = split_text_with_metadata(pages, f.filename)
            all_new_docs.extend(docs)
            state.processed_files.append(f.filename)
            state.file_documents[f.filename] = docs
            results.append({"name": f.filename, "status": "ok", "chunks": len(docs)})
        else:
            results.append({"name": f.filename, "status": "error", "reason": "无法提取文本"})

    if all_new_docs:
        state.vectorstore = create_or_update_vectorstore(
            all_new_docs, embeddings, state.vectorstore,
        )

    return {"results": results, "total_documents": len(state.processed_files)}


@app.get("/api/documents")
async def list_documents():
    return {
        "documents": [
            {"name": name, "chunks": len(state.file_documents.get(name, []))}
            for name in state.processed_files
        ],
    }


@app.delete("/api/documents/{filename:path}")
async def delete_document(filename: str):
    if filename not in state.processed_files:
        raise HTTPException(status_code=404, detail="文献不存在")

    state.processed_files.remove(filename)
    state.file_documents.pop(filename, None)

    embeddings = get_embeddings()
    state.vectorstore = rebuild_vectorstore(state.file_documents, embeddings)
    return {"status": "ok", "deleted": filename}


@app.delete("/api/documents")
async def clear_all_documents():
    state.vectorstore = None
    state.processed_files.clear()
    state.file_documents.clear()
    state.chat_history.clear()
    clear_vectorstore()
    return {"status": "ok"}


# ── Multi-turn context helper ────────────────────────────────────


def _build_contextual_question(question: str, history: list[dict]) -> str:
    if not history:
        return question
    recent = history[-(MAX_CONTEXT_TURNS * 2):]
    parts: list[str] = []
    total = 0
    for msg in reversed(recent):
        text = msg["content"]
        if len(text) > 500:
            text = text[:500] + "…"
        if total + len(text) > MAX_CONTEXT_CHARS:
            break
        role = "用户" if msg["role"] == "user" else "助手"
        parts.insert(0, f"[{role}] {text}")
        total += len(text)
    if not parts:
        return question
    return "[对话上下文]\n" + "\n".join(parts) + f"\n\n[当前问题]\n{question}"


# ── Pipeline ─────────────────────────────────────────────────────

SendFn = Callable[..., None]

_LABEL_DONE = {
    "正在搜索文献…": "搜索完成",
    "正在验证…": "验证完成",
    "正在生成…": "生成完成",
}


class StepCollector:
    """Wraps a *send* callback, forwarding every event while also
    building a list of completed pipeline steps for persistence."""

    def __init__(self, send: SendFn) -> None:
        self._send = send
        self.steps: list[dict] = []
        self._cur: dict | None = None

    def __call__(self, event_type: str, **data: object) -> None:
        self._send(event_type, **data)

        if event_type == "agent_start":
            self._cur = {
                "agent": data.get("agent", ""),
                "label": data.get("label", ""),
                "status": "running",
                "content": "",
                "toolCalls": [],
            }
        elif event_type == "content_delta" and self._cur:
            self._cur["content"] += data.get("content", "")
        elif event_type == "tool_call" and self._cur:
            self._cur["toolCalls"].append({
                "tool": data.get("tool", ""),
                "args": data.get("args", {}),
                "result": data.get("result", ""),
            })
            self._cur["content"] = ""
        elif event_type == "agent_complete" and self._cur:
            self._cur["status"] = "complete"
            self._cur["toolCallCount"] = data.get("tool_calls", 0)
            self._cur["iterations"] = data.get("iterations", 0)
            label = str(self._cur["label"])
            for old, new in _LABEL_DONE.items():
                label = label.replace(old, new)
            self._cur["label"] = label
            self.steps.append(self._cur)
            self._cur = None
        elif event_type == "agent_error" and self._cur:
            self._cur["status"] = "error"
            self._cur["content"] = data.get("error", "")
            self.steps.append(self._cur)
            self._cur = None
        elif event_type == "info":
            self.steps.append({
                "agent": "info",
                "label": data.get("message", ""),
                "status": "complete",
                "content": "",
                "toolCalls": [],
            })

    def finalize(self) -> None:
        """Close any orphaned step that was never completed."""
        if self._cur:
            self._cur["status"] = "error"
            self._cur["label"] = str(self._cur["label"]).rstrip("…")
            self.steps.append(self._cur)
            self._cur = None


def _run_pipeline(question: str, send: SendFn) -> None:
    """Execute the multi-agent pipeline, emitting SSE events via *send*."""
    client = state.openai_client
    model = state.openai_model
    vs = state.vectorstore

    ctx_question = _build_contextual_question(question, state.chat_history)

    def tool_exec(name: str, args: dict) -> str:
        return execute_tool(name, args, vs)

    researcher = ResearcherAgent(client, model, tool_exec)
    critic = CriticAgent(client, model, tool_exec)
    synthesizer = SynthesizerAgent(client, model)

    # ── Step 1: Researcher ──
    send("agent_start", agent="researcher", label="Agent A（资料搜集员）正在搜索文献…")
    result_a = researcher.run(
        ctx_question,
        on_tool_call=lambda n, a, r: send("tool_call", agent="researcher", tool=n, args=a, result=r[:300]),
        on_content_delta=lambda c: send("content_delta", agent="researcher", content=c),
    )
    if result_a.success:
        send("agent_complete", agent="researcher",
             tool_calls=result_a.tool_calls_made, iterations=result_a.iterations)
    else:
        send("agent_error", agent="researcher", error=result_a.error)
        return

    current_research = result_a.output
    last_critic_output = ""
    feedback_rounds = 0

    # ── Step 2: Critic (+ feedback loop) ──
    for round_idx in range(MAX_FEEDBACK_ROUNDS + 1):
        label = (
            "Agent B（批判审查员）正在验证…"
            if round_idx == 0
            else f"Agent B · 第 {round_idx + 1} 轮审查"
        )
        send("agent_start", agent="critic", label=label)
        result_b = critic.run(
            ctx_question,
            current_research,
            on_tool_call=lambda n, a, r: send("tool_call", agent="critic", tool=n, args=a, result=r[:300]),
            on_content_delta=lambda c: send("content_delta", agent="critic", content=c),
        )
        if result_b.success:
            send("agent_complete", agent="critic",
                 tool_calls=result_b.tool_calls_made, iterations=result_b.iterations)
        else:
            send("agent_error", agent="critic", error=result_b.error)
            return

        last_critic_output = result_b.output

        if not CriticAgent.needs_revision(result_b.output):
            break
        if round_idx == MAX_FEEDBACK_ROUNDS:
            send("info", message="已达最大反馈轮次，继续生成综述。")
            break

        feedback_rounds += 1
        send("agent_start", agent="researcher",
             label=f"Agent A 补充检索 · 第 {feedback_rounds} 轮")
        revised = researcher.run_with_feedback(
            ctx_question,
            result_b.output,
            on_tool_call=lambda n, a, r: send("tool_call", agent="researcher", tool=n, args=a, result=r[:300]),
            on_content_delta=lambda c: send("content_delta", agent="researcher", content=c),
        )
        if revised.success:
            current_research = revised.output
            send("agent_complete", agent="researcher",
                 tool_calls=revised.tool_calls_made, iterations=revised.iterations)
        else:
            send("agent_error", agent="researcher",
                 error=revised.error or "修订未能完成")
            send("info", message="使用上一轮结果继续。")
            break

    if feedback_rounds > 0:
        send("info", message=f"经过 {feedback_rounds} 轮反馈修订")

    # ── Step 3: Synthesizer ──
    send("agent_start", agent="synthesizer", label="Agent C（综述撰写者）正在生成…")
    result_c = synthesizer.run(
        ctx_question,
        current_research,
        last_critic_output,
        on_content_delta=lambda c: send("content_delta", agent="synthesizer", content=c),
    )
    if result_c.success:
        send("agent_complete", agent="synthesizer",
             tool_calls=result_c.tool_calls_made, iterations=result_c.iterations)
        send("result", content=result_c.output)
        state.chat_history.append({"role": "assistant", "content": result_c.output})
    else:
        send("agent_error", agent="synthesizer", error=result_c.error)


# ── SSE ask endpoint ─────────────────────────────────────────────


@app.post("/api/ask")
async def ask(req: AskRequest):
    if state.vectorstore is None:
        raise HTTPException(status_code=400, detail="请先上传文献")
    if state.openai_client is None:
        raise HTTPException(status_code=400, detail="请先配置 API Key")

    question = req.question
    state.chat_history.append({"role": "user", "content": question})

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def send(event_type: str, **data: object) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, {"type": event_type, **data})
        except RuntimeError:
            pass

    def pipeline_worker() -> None:
        collector = StepCollector(send)
        try:
            _run_pipeline(question, collector)
        except Exception:
            logger.exception("Pipeline error")
            send("error", message="管道执行出现内部错误")
        finally:
            collector.finalize()
            if collector.steps and state.chat_history:
                for msg in reversed(state.chat_history):
                    if msg["role"] == "assistant":
                        msg["steps"] = collector.steps
                        break
            send("done")
            try:
                loop.call_soon_threadsafe(queue.put_nowait, None)
            except RuntimeError:
                pass

    async def event_stream():
        loop.run_in_executor(None, pipeline_worker)
        while True:
            event = await queue.get()
            if event is None:
                break
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Chat history ─────────────────────────────────────────────────


@app.get("/api/history")
async def get_history():
    return {"messages": state.chat_history}


@app.delete("/api/history")
async def clear_history():
    state.chat_history.clear()
    return {"status": "ok"}
