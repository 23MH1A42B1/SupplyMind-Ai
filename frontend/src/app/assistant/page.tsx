"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  FileText,
  MessageSquarePlus,
  Send,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorBanner,
  Input,
} from "@/components/ui/primitives";
import { apiRequest, getApiBaseUrl, getStoredToken } from "@/lib/api";

const SUGGESTED_QUESTIONS = [
  "What is our current inventory status?",
  "Which products are at high risk of stockout?",
  "Which shipments may be delayed due to weather or transit?",
  "Which suppliers have the highest risk?",
  "Summarize the supply-chain performance and active alerts.",
];

interface ChatMsg {
  role: "user" | "assistant";
  content: string;
  tools_used?: string[];
  sources?: Array<{
    filename: string;
    chunk_index: number;
    score: number;
    excerpt: string;
  }>;
}

export default function AssistantPage() {
  const queryClient = useQueryClient();
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [inputText, setInputText] = useState("");
  const [uploadErr, setUploadErr] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const convsQ = useQuery({
    queryKey: ["copilot-conversations"],
    queryFn: () =>
      apiRequest<Array<{ id: number; title: string; message_count: number; updated_at: string }>>(
        "/assistant/conversations"
      ),
  });

  const docsQ = useQuery({
    queryKey: ["rag-documents"],
    queryFn: () =>
      apiRequest<
        Array<{
          id: number;
          filename: string;
          file_type: string;
          chunk_count: number;
          prompt_injection_flagged: boolean;
        }>
      >("/documents"),
  });

  const loadConversation = async (id: number) => {
    const conv = await apiRequest<{
      id: number;
      messages: ChatMsg[];
    }>(`/assistant/conversations/${id}`);
    setSessionId(conv.id);
    setMessages(conv.messages);
  };

  const chatMut = useMutation({
    mutationFn: (msg: string) =>
      apiRequest<{
        session_id: number;
        answer: string;
        llm_mode: string;
        tools_used: string[];
        sources: ChatMsg["sources"];
      }>("/assistant/chat", {
        method: "POST",
        body: JSON.stringify({ message: msg, session_id: sessionId }),
      }),
    onSuccess: (data) => {
      setSessionId(data.session_id);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.answer,
          tools_used: data.tools_used,
          sources: data.sources,
        },
      ]);
      queryClient.invalidateQueries({ queryKey: ["copilot-conversations"] });
    },
  });

  const sendMessage = (text?: string) => {
    const q = (text ?? inputText).trim();
    if (!q || chatMut.isPending) return;
    setMessages((prev) => [...prev, { role: "user", content: q }]);
    if (!text) setInputText("");
    chatMut.mutate(q);
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadErr(null);
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const token = getStoredToken();
      const res = await fetch(`${getApiBaseUrl()}/documents/upload`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Upload failed");
      }
      await queryClient.invalidateQueries({ queryKey: ["rag-documents"] });
    } catch (err) {
      setUploadErr(err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const deleteDocMut = useMutation({
    mutationFn: (id: number) => apiRequest(`/documents/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["rag-documents"] }),
  });

  const deleteConvMut = useMutation({
    mutationFn: (id: number) => apiRequest(`/assistant/conversations/${id}`, { method: "DELETE" }),
    onSuccess: (_, id) => {
      if (sessionId === id) {
        setSessionId(null);
        setMessages([]);
      }
      queryClient.invalidateQueries({ queryKey: ["copilot-conversations"] });
    },
  });

  return (
    <AppShell>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left Panel: Conversations & RAG Documents */}
        <div className="space-y-5 lg:col-span-4">
          <Card>
            <CardHeader
              title="Conversations"
              action={
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setSessionId(null);
                    setMessages([]);
                  }}
                >
                  <MessageSquarePlus className="h-3.5 w-3.5" /> New
                </Button>
              }
            />
            <div className="max-h-52 space-y-1.5 overflow-y-auto">
              {(convsQ.data || []).length === 0 ? (
                <p className="text-xs text-slate-400">No saved conversations yet.</p>
              ) : (
                (convsQ.data || []).map((c) => (
                  <div
                    key={c.id}
                    className={`flex items-center justify-between rounded-lg px-2.5 py-2 text-xs ${
                      sessionId === c.id ? "bg-violet-50 text-[#6D5AE6]" : "bg-slate-50 text-slate-700"
                    }`}
                  >
                    <button
                      onClick={() => loadConversation(c.id)}
                      className="flex-1 truncate text-left font-medium"
                    >
                      {c.title}
                    </button>
                    <button
                      onClick={() => deleteConvMut.mutate(c.id)}
                      className="ml-2 text-slate-400 hover:text-[#DC2626]"
                      title="Delete conversation"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </Card>

          <Card>
            <CardHeader
              title="RAG Knowledge Base"
              subtitle="Upload PDF, DOCX, or TXT SOPs (pgvector + BM25)"
            />
            {uploadErr && <div className="mb-3"><ErrorBanner message={uploadErr} /></div>}
            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-[#6D5AE6]/50 bg-violet-50/40 px-4 py-3 text-xs font-semibold text-[#6D5AE6] hover:bg-violet-50">
              <Upload className="h-4 w-4" />
              {uploading ? "Indexing chunks..." : "Upload Document (PDF / DOCX / TXT)"}
              <input
                type="file"
                accept=".pdf,.docx,.txt"
                className="hidden"
                onChange={handleFileUpload}
              />
            </label>

            <div className="mt-3 max-h-56 space-y-2 overflow-y-auto">
              {(docsQ.data || []).map((d) => (
                <div key={d.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 font-medium text-slate-800 truncate">
                      <FileText className="h-3.5 w-3.5 shrink-0 text-[#4F46E5]" />
                      <span className="truncate">{d.filename}</span>
                    </div>
                    <div className="mt-0.5 flex items-center gap-2 text-[11px] text-slate-400">
                      <span>{d.chunk_count} chunks</span>
                      {d.prompt_injection_flagged && (
                        <span className="inline-flex items-center gap-0.5 text-amber-600">
                          <ShieldAlert className="h-3 w-3" /> Sanitized
                        </span>
                      )}
                    </div>
                  </div>
                  <button
                    onClick={() => deleteDocMut.mutate(d.id)}
                    className="ml-2 text-slate-400 hover:text-[#DC2626]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </Card>
        </div>

        {/* Right Panel: Copilot Chat */}
        <Card className="flex h-[78vh] flex-col lg:col-span-8">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#6D5AE6] to-[#0EA5E9] text-white">
                <Bot className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-base font-bold text-slate-900">SupplyMind Copilot</h1>
                <p className="text-xs text-slate-500">
                  Grounded in live PostgreSQL operational data, ML APIs & Hybrid RAG
                </p>
              </div>
            </div>
            {messages.length > 0 && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setSessionId(null);
                  setMessages([]);
                }}
              >
                Clear Chat
              </Button>
            )}
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto py-4">
            {messages.length === 0 ? (
              <div className="space-y-4 py-6">
                <p className="text-center text-sm text-slate-500">
                  Ask questions about inventory, stockout predictions, weather delays, supplier risk, or uploaded SOP documents.
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {SUGGESTED_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      onClick={() => sendMessage(q)}
                      className="rounded-full border border-slate-200 bg-slate-50 px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:border-[#6D5AE6] hover:text-[#6D5AE6]"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m, idx) => (
                <div
                  key={idx}
                  className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm ${
                      m.role === "user"
                        ? "bg-[#6D5AE6] text-white"
                        : "border border-slate-200 bg-slate-50 text-slate-800"
                    }`}
                  >
                    <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>
                    {m.tools_used && m.tools_used.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1 border-t border-slate-200/70 pt-2">
                        {m.tools_used.map((t) => (
                          <Badge key={t} tone="purple">
                            {t}
                          </Badge>
                        ))}
                      </div>
                    )}
                    {m.sources && m.sources.length > 0 && (
                      <div className="mt-2 space-y-1 border-t border-slate-200/70 pt-2 text-xs text-slate-600">
                        <div className="font-semibold">Document Sources:</div>
                        {m.sources.map((s, si) => (
                          <div key={si} className="rounded bg-white px-2 py-1 border border-slate-100">
                            <strong>{s.filename}</strong> (chunk #{s.chunk_index}, score {s.score}): &ldquo;{s.excerpt}...&rdquo;
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}
            {chatMut.isPending && (
              <div className="text-xs text-slate-400">SupplyMind Copilot is querying operational tools & RAG index...</div>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex gap-2 border-t border-slate-100 pt-3"
          >
            <Input
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              placeholder="Ask SupplyMind Copilot about stockouts, weather risks, shipments, or SOPs..."
            />
            <Button type="submit" loading={chatMut.isPending}>
              <Send className="h-4 w-4" /> Send
            </Button>
          </form>
        </Card>
      </div>
    </AppShell>
  );
}
