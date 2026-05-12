"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  FileText,
  Loader2,
  Settings,
  Trash2,
  Upload,
  X,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import type { AppStatus, DocumentInfo } from "@/lib/types";
import { BACKEND } from "@/lib/api";

interface UploadResult {
  name: string;
  status: "ok" | "error" | "skipped";
  reason?: string;
  chunks?: number;
}

interface Props {
  open: boolean;
  onToggle: () => void;
  status: AppStatus;
  onStatusChange: () => void;
}

function fmtSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function Sidebar({ open, onToggle, status, onStatusChange }: Props) {
  /* ── Config state ── */
  const [cfgOpen, setCfgOpen] = useState(!status.configured);
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("https://api.openai.com/v1");
  const [model, setModel] = useState("gpt-4");
  const [saving, setSaving] = useState(false);
  const [cfgOk, setCfgOk] = useState(false);

  /* ── Upload state ── */
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [pending, setPending] = useState<File[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadResults, setUploadResults] = useState<UploadResult[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);

  const fetchDocs = useCallback(async () => {
    try {
      const r = await fetch(`${BACKEND}/api/documents`);
      if (r.ok) {
        const d = await r.json();
        setDocs(d.documents);
      }
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    fetchDocs();
  }, [fetchDocs]);

  useEffect(() => {
    setCfgOpen(!status.configured);
  }, [status.configured]);

  /* ── Handlers ── */

  const saveConfig = async () => {
    if (!apiKey.trim()) return;
    setSaving(true);
    setCfgOk(false);
    try {
      const r = await fetch(`${BACKEND}/api/config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ api_key: apiKey, base_url: baseUrl, model }),
      });
      if (r.ok) {
        setCfgOk(true);
        onStatusChange();
        setTimeout(() => setCfgOk(false), 2000);
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const all = Array.from(e.dataTransfer.files);
    const pdfs = all.filter((f) => f.type === "application/pdf" || f.name.toLowerCase().endsWith(".pdf"));
    const rejected = all.length - pdfs.length;
    if (rejected > 0) {
      setUploadResults((prev) => [
        ...prev,
        { name: `${rejected} 个非 PDF 文件`, status: "error", reason: "仅支持 PDF 格式" },
      ]);
    }
    if (pdfs.length) setPending((p) => [...p, ...pdfs]);
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length) setPending((p) => [...p, ...files]);
    e.target.value = "";
  };

  const removePending = (i: number) =>
    setPending((p) => p.filter((_, idx) => idx !== i));

  const uploadFiles = async () => {
    if (!pending.length) return;
    setUploading(true);
    setUploadResults([]);
    try {
      const fd = new FormData();
      pending.forEach((f) => fd.append("files", f));
      const r = await fetch(`${BACKEND}/api/upload`, { method: "POST", body: fd });
      if (r.ok) {
        const data = await r.json();
        setUploadResults(data.results ?? []);
        const allOk = (data.results as UploadResult[]).every((x) => x.status === "ok" || x.status === "skipped");
        if (allOk) setPending([]);
        else setPending((p) => p.filter((f) => (data.results as UploadResult[]).some((x) => x.name === f.name && x.status === "error")));
        await fetchDocs();
        onStatusChange();
      } else {
        setUploadResults([{ name: "上传请求", status: "error", reason: `HTTP ${r.status}` }]);
      }
    } catch (err) {
      setUploadResults([{ name: "上传请求", status: "error", reason: String(err) }]);
    } finally {
      setUploading(false);
    }
  };

  const deleteDoc = async (name: string) => {
    await fetch(`${BACKEND}/api/documents/${encodeURIComponent(name)}`, {
      method: "DELETE",
    });
    await fetchDocs();
    onStatusChange();
  };

  const clearAll = async () => {
    await fetch(`${BACKEND}/api/documents`, { method: "DELETE" });
    setDocs([]);
    onStatusChange();
  };

  if (!open) return null;

  return (
    <aside className="w-72 shrink-0 bg-[#0a0e14] border-r border-white/[0.06] flex flex-col h-screen overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-white/[0.06]">
        <span className="text-sm font-semibold tracking-tight">🗂️ 控制面板</span>
        <button
          onClick={onToggle}
          className="p-1 rounded hover:bg-white/[0.06] transition-colors"
        >
          <X className="w-4 h-4 text-[#8b949e]" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-4">
        {/* ── Config panel ── */}
        <section>
          <button
            onClick={() => setCfgOpen(!cfgOpen)}
            className="flex items-center gap-2 w-full text-sm font-medium text-[#8b949e] hover:text-[#c9d1d9] transition-colors mb-2"
          >
            {cfgOpen ? (
              <ChevronDown className="w-3.5 h-3.5" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5" />
            )}
            <Settings className="w-3.5 h-3.5" />
            <span>核心引擎配置</span>
            {status.configured && !cfgOpen && (
              <CheckCircle2 className="w-3.5 h-3.5 text-green-500 ml-auto" />
            )}
          </button>

          {cfgOpen && (
            <div className="space-y-2.5 pl-1 anim-in">
              <input
                type="password"
                placeholder="API Key"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                className="w-full bg-surface border border-white/[0.08] rounded-md px-3 py-1.5 text-xs
                           placeholder:text-[#484f58] focus:outline-none focus:border-primary/40 transition-colors"
              />
              <input
                placeholder="Base URL"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                className="w-full bg-surface border border-white/[0.08] rounded-md px-3 py-1.5 text-xs
                           placeholder:text-[#484f58] focus:outline-none focus:border-primary/40 transition-colors"
              />
              <input
                placeholder="模型名称"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="w-full bg-surface border border-white/[0.08] rounded-md px-3 py-1.5 text-xs
                           placeholder:text-[#484f58] focus:outline-none focus:border-primary/40 transition-colors"
              />
              <button
                onClick={saveConfig}
                disabled={saving || !apiKey.trim()}
                className="w-full flex items-center justify-center gap-1.5 bg-primary/90 hover:bg-primary
                           text-white text-xs font-medium rounded-md py-1.5
                           disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                {saving ? (
                  <Loader2 className="w-3 h-3 animate-spin" />
                ) : cfgOk ? (
                  <CheckCircle2 className="w-3 h-3" />
                ) : null}
                {cfgOk ? "已保存" : "保存配置"}
              </button>
            </div>
          )}
        </section>

        {/* ── Upload zone ── */}
        <section>
          <p className="text-sm font-medium text-[#8b949e] mb-2 flex items-center gap-2">
            <Upload className="w-3.5 h-3.5" />
            上传文献
          </p>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
            onClick={() => inputRef.current?.click()}
            className={`border-2 border-dashed rounded-lg p-4 text-center cursor-pointer transition-colors
              ${dragOver ? "border-primary/60 bg-primary/5" : "border-white/[0.08] hover:border-white/[0.15]"}`}
          >
            <Upload className="w-5 h-5 mx-auto mb-1.5 text-[#8b949e]" />
            <p className="text-xs text-[#8b949e]">
              拖拽 PDF 到此处，或点击选择
            </p>
            <p className="text-[10px] text-[#484f58] mt-1">
              仅支持 PDF，单文件最大 50 MB
            </p>
            <input
              ref={inputRef}
              type="file"
              accept=".pdf"
              multiple
              onChange={handleFileSelect}
              className="hidden"
            />
          </div>

          {/* Upload results */}
          {uploadResults.length > 0 && (
            <div className="mt-2 space-y-1">
              {uploadResults.map((r, i) => (
                <div
                  key={`res-${i}`}
                  className={`flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs ${
                    r.status === "ok"
                      ? "bg-green-500/10 text-green-400"
                      : r.status === "skipped"
                        ? "bg-yellow-500/10 text-yellow-400"
                        : "bg-red-500/10 text-red-400"
                  }`}
                >
                  {r.status === "ok" ? (
                    <CheckCircle2 className="w-3 h-3 shrink-0" />
                  ) : r.status === "skipped" ? (
                    <AlertTriangle className="w-3 h-3 shrink-0" />
                  ) : (
                    <XCircle className="w-3 h-3 shrink-0" />
                  )}
                  <span className="flex-1 truncate">{r.name}</span>
                  <span className="text-[10px] opacity-80">
                    {r.status === "ok"
                      ? `${r.chunks} 块`
                      : r.reason ?? r.status}
                  </span>
                </div>
              ))}
              <button
                onClick={() => setUploadResults([])}
                className="text-[10px] text-[#484f58] hover:text-[#8b949e] transition-colors"
              >
                清除提示
              </button>
            </div>
          )}

          {/* Pending files */}
          {pending.length > 0 && (
            <div className="mt-2 space-y-1">
              {pending.map((f, i) => (
                <div
                  key={`${f.name}-${i}`}
                  className="flex items-center gap-2 bg-surface rounded-md px-2.5 py-1.5 text-xs"
                >
                  <FileText className="w-3.5 h-3.5 text-primary shrink-0" />
                  <span className="flex-1 truncate">{f.name}</span>
                  <span className="text-[10px] text-[#484f58]">{fmtSize(f.size)}</span>
                  <button
                    onClick={() => removePending(i)}
                    className="p-0.5 hover:bg-white/[0.06] rounded transition-colors"
                  >
                    <X className="w-3 h-3 text-[#8b949e]" />
                  </button>
                </div>
              ))}
              <button
                onClick={uploadFiles}
                disabled={uploading}
                className="w-full flex items-center justify-center gap-1.5 bg-primary/90 hover:bg-primary
                           text-white text-xs font-medium rounded-md py-1.5 mt-1
                           disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                {uploading && <Loader2 className="w-3 h-3 animate-spin" />}
                {uploading ? "处理中…" : `⚡ 处理 ${pending.length} 个文件`}
              </button>
            </div>
          )}
        </section>

        {/* ── Document list ── */}
        <section>
          <p className="text-sm font-medium text-[#8b949e] mb-2 flex items-center gap-2">
            <FileText className="w-3.5 h-3.5" />
            知识库
            {docs.length > 0 && (
              <span className="ml-auto text-[10px] bg-primary/15 text-primary px-1.5 py-0.5 rounded-full font-semibold">
                {docs.length} 篇
              </span>
            )}
          </p>

          {docs.length === 0 ? (
            <p className="text-xs text-[#484f58] text-center py-3">
              暂无文献
            </p>
          ) : (
            <div className="space-y-1">
              {docs.map((d) => (
                <div
                  key={d.name}
                  className="group flex items-center gap-2 bg-surface/60 rounded-md px-2.5 py-1.5 text-xs"
                >
                  <FileText className="w-3 h-3 text-primary/60 shrink-0" />
                  <span className="flex-1 truncate" title={d.name}>
                    {d.name}
                  </span>
                  <span className="text-[10px] text-[#484f58]">
                    {d.chunks}块
                  </span>
                  <button
                    onClick={() => deleteDoc(d.name)}
                    className="p-0.5 opacity-0 group-hover:opacity-100 hover:bg-white/[0.06] rounded transition-all"
                  >
                    <Trash2 className="w-3 h-3 text-red-400/70" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Footer */}
      {docs.length > 0 && (
        <div className="shrink-0 border-t border-white/[0.06] px-3 py-2.5">
          <button
            onClick={clearAll}
            className="w-full text-xs text-red-400/80 hover:text-red-400 hover:bg-red-400/5
                       rounded-md py-1.5 transition-colors"
          >
            🗑️ 清空知识库
          </button>
        </div>
      )}
    </aside>
  );
}
