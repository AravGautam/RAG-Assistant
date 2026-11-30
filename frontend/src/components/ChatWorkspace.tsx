"use client";

import React, { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Send,
  Paperclip,
  Download,
  Trash2,
  ChevronDown,
  ChevronUp,
  Search,
  Bot,
  User,
  Lock,
  Loader2,
  RefreshCw,
} from "lucide-react";
import { ChatMessage, Citation, UserProfile } from "@/lib/api";

interface ChatWorkspaceProps {
  user: UserProfile;
  documents: string[];
  totalChunks: number;
  messages: ChatMessage[];
  streaming: boolean;
  scope: string;
  onScopeChange: (val: string) => void;
  onSendMessage: (query: string) => void;
  onJumpToCitation: (cite: Citation) => void;
  onOpenUpload: () => void;
  onClearWorkspace: () => Promise<void>;
}

const STARTER_PROMPTS = [
  {
    label: "Summarize document",
    prompt: "Give me a clear, structured summary of the main topics in this document.",
  },
  {
    label: "Key takeaways",
    prompt: "List the most important takeaways and verified facts with page citations.",
  },
  {
    label: "Diagrams & tables",
    prompt: "Explain any architecture diagrams, charts, or tables present in the document.",
  },
];

export default function ChatWorkspace({
  user,
  documents,
  totalChunks,
  messages,
  streaming,
  scope,
  onScopeChange,
  onSendMessage,
  onJumpToCitation,
  onOpenUpload,
  onClearWorkspace,
}: ChatWorkspaceProps) {
  const [input, setInput] = useState("");
  const [expandedCites, setExpandedCites] = useState<Record<string, boolean>>({});
  const [confirmClear, setConfirmClear] = useState(false);
  const [clearing, setClearing] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || streaming) return;
    setInput("");
    onSendMessage(trimmed);
  };

  const handleExportMarkdown = () => {
    const lines = [
      "# PDF Assistant — Conversation Report",
      `**Generated:** ${new Date().toLocaleString()}`,
      `**User:** ${user.username} (${user.email})`,
      `**Workspace:** ${user.workspace_name}`,
      `**Files:** ${documents.join(", ") || "None"}`,
      "",
      "---",
      "",
    ];

    for (const msg of messages) {
      if (msg.role === "user") {
        lines.push(`### Q: ${msg.content}`);
      } else {
        lines.push(`**Answer:**\n${msg.content}\n`);
        if (msg.citations?.length) {
          lines.push("**Sources:**");
          for (const c of msg.citations) {
            lines.push(`- *[${c.filename} - Page ${c.page}]* ${c.content.slice(0, 140)}...`);
          }
          lines.push("");
        }
        lines.push("---\n");
      }
    }

    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `chat_report_${Date.now()}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleClear = async () => {
    if (!confirmClear) {
      setConfirmClear(true);
      setTimeout(() => setConfirmClear(false), 4000);
      return;
    }
    setClearing(true);
    try {
      await onClearWorkspace();
    } finally {
      setClearing(false);
      setConfirmClear(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-900/70">
      {/* Scrollable Chat Feed */}
      <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4 sm:px-5">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center py-10 text-center">
            <h3 className="text-base font-semibold text-slate-900 dark:text-white">
              Ask about your documents
            </h3>
            <p className="mt-1 max-w-md text-xs text-slate-500 dark:text-zinc-400">
              Answers are grounded directly in your uploaded files with links to the
              exact source pages.
            </p>

            <div className="mt-6 grid w-full max-w-xl gap-2.5 sm:grid-cols-3">
              {STARTER_PROMPTS.map((item) => (
                <button
                  key={item.label}
                  type="button"
                  disabled={streaming}
                  onClick={() => onSendMessage(item.prompt)}
                  className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-3 text-left text-xs transition hover:border-slate-400 hover:bg-slate-100 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-950/70 dark:hover:border-zinc-600 dark:hover:bg-zinc-900"
                >
                  <div className="font-semibold text-slate-900 dark:text-zinc-100">
                    {item.label}
                  </div>
                  <div className="mt-1 line-clamp-2 text-[11px] text-slate-500 dark:text-zinc-400">
                    {item.prompt}
                  </div>
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            const isUser = msg.role === "user";
            const isOpen = !!expandedCites[msg.id];
            return (
              <div
                key={msg.id}
                className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
              >
                {!isUser && (
                  <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-slate-100 text-slate-700 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300">
                    <Bot className="h-4 w-4" />
                  </div>
                )}

                <div
                  className={`max-w-[88%] rounded-xl px-4 py-3 text-sm ${
                    isUser
                      ? "bg-slate-900 text-white dark:bg-zinc-100 dark:text-zinc-950"
                      : "border border-slate-200 bg-slate-50 text-slate-900 dark:border-zinc-800 dark:bg-zinc-950/80 dark:text-zinc-100"
                  }`}
                >
                  {isUser ? (
                    <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                  ) : (
                    <>
                      {msg.content ? (
                        <div className="markdown-body text-sm text-slate-800 dark:text-zinc-100">
                          <ReactMarkdown remarkPlugins={[remarkGfm]}>
                            {msg.content}
                          </ReactMarkdown>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-zinc-400">
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          <span>Reading your documents...</span>
                        </div>
                      )}

                      {/* Citations Accordion */}
                      {msg.citations && msg.citations.length > 0 && (
                        <div className="mt-3 border-t border-slate-200 pt-2.5 dark:border-zinc-800">
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedCites((prev) => ({
                                ...prev,
                                [msg.id]: !prev[msg.id],
                              }))
                            }
                            className="flex w-full items-center justify-between rounded-lg bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 shadow-sm transition hover:bg-slate-100 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
                          >
                            <span>Sources ({msg.citations.length} references)</span>
                            {isOpen ? (
                              <ChevronUp className="h-3.5 w-3.5" />
                            ) : (
                              <ChevronDown className="h-3.5 w-3.5" />
                            )}
                          </button>

                          {isOpen && (
                            <div className="mt-2 space-y-2">
                              {msg.citations.map((cite) => (
                                <div
                                  key={`${msg.id}-c-${cite.source_id}`}
                                  className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs dark:border-zinc-800 dark:bg-zinc-900/90"
                                >
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-semibold text-slate-900 dark:text-zinc-200">
                                      Source {cite.source_id} · {cite.filename} (Page{" "}
                                      {cite.page})
                                    </span>
                                    <div className="flex items-center gap-2">
                                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700 dark:bg-zinc-800 dark:text-zinc-300">
                                        {cite.score.toFixed(2)}
                                      </span>
                                      <button
                                        type="button"
                                        onClick={() => onJumpToCitation(cite)}
                                        className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-800 transition hover:bg-slate-900 hover:text-white dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100 dark:hover:bg-zinc-100 dark:hover:text-zinc-950"
                                      >
                                        <Search className="h-3 w-3" />
                                        P.{cite.page}
                                      </button>
                                    </div>
                                  </div>
                                  <p className="mt-1.5 line-clamp-3 border-l-2 border-slate-300 pl-2 text-[11px] leading-relaxed text-slate-600 dark:border-zinc-700 dark:text-zinc-400">
                                    {cite.content}
                                  </p>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      {/* Metrics footer */}
                      {(msg.elapsedSec !== undefined || msg.effectiveQuery) && (
                        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-500 dark:text-zinc-500">
                          {msg.elapsedSec !== undefined && (
                            <span>{msg.elapsedSec.toFixed(1)}s</span>
                          )}
                          <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-500">
                            <Lock className="h-3 w-3" /> Private
                          </span>
                          {msg.citations && <span>· {msg.citations.length} sources</span>}
                          {msg.effectiveQuery && (
                            <span className="inline-flex items-center gap-1 italic">
                              <RefreshCw className="h-3 w-3" />
                              &ldquo;{msg.effectiveQuery}&rdquo;
                            </span>
                          )}
                        </div>
                      )}
                    </>
                  )}
                </div>

                {isUser && (
                  <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-slate-100 text-slate-700 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
                    <User className="h-4 w-4" />
                  </div>
                )}
              </div>
            );
          })
        )}
        <div ref={bottomRef} />
      </div>

      {/* Action Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50/90 px-3.5 py-2 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onOpenUpload}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 shadow-sm transition hover:bg-slate-100 hover:text-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-200 dark:hover:border-zinc-600"
          >
            <Paperclip className="h-3.5 w-3.5 text-slate-500 dark:text-zinc-400" />
            <span>Upload</span>
          </button>

          <button
            type="button"
            disabled={messages.length === 0}
            onClick={handleExportMarkdown}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 shadow-sm transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-200"
          >
            <Download className="h-3.5 w-3.5 text-slate-500 dark:text-zinc-400" />
            <span>Export</span>
          </button>

          <button
            type="button"
            disabled={clearing}
            onClick={handleClear}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium shadow-sm transition ${
              confirmClear
                ? "border-rose-500 bg-rose-600 text-white"
                : "border-slate-300 bg-white text-slate-700 hover:border-rose-300 hover:text-rose-600 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:border-rose-500/40 dark:hover:text-rose-300"
            }`}
          >
            <Trash2 className="h-3.5 w-3.5" />
            <span>{clearing ? "Clearing..." : confirmClear ? "Confirm Clear?" : "Clear"}</span>
          </button>
        </div>

        <select
          value={scope}
          onChange={(e) => onScopeChange(e.target.value)}
          className="max-w-[230px] truncate rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 outline-none focus:border-slate-500 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-200"
          title="Search Scope"
        >
          <option value="__all__">All Workspace Files</option>
          <option value="__session__">Uploaded This Session</option>
          {documents.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
      </div>

      {/* Chat Input */}
      <form
        onSubmit={handleSubmit}
        className="border-t border-slate-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-950"
      >
        <div className="flex items-end gap-2 rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 focus-within:border-slate-900 dark:border-zinc-800 dark:bg-zinc-900 dark:focus-within:border-zinc-500">
          <textarea
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSubmit();
              }
            }}
            placeholder="Ask a question about your documents..."
            className="max-h-32 flex-1 resize-none bg-transparent text-sm text-slate-900 placeholder-slate-400 outline-none dark:text-white dark:placeholder-zinc-500"
          />
          <button
            type="submit"
            disabled={!input.trim() || streaming}
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-900 text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
            title="Send message"
          >
            {streaming ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
          </button>
        </div>
      </form>
    </div>
  );
}
