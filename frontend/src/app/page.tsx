"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  BookOpen,
  LogOut,
  Columns2,
  MessageSquare,
  Loader2,
  Sun,
  Moon,
} from "lucide-react";
import AuthScreen from "@/components/AuthScreen";
import ChatWorkspace from "@/components/ChatWorkspace";
import DocumentViewer from "@/components/DocumentViewer";
import UploadDropzone from "@/components/UploadDropzone";
import WorkspaceHome from "@/components/WorkspaceHome";
import { useAnimatedTheme } from "@/lib/theme";
import {
  ApiError,
  AuthResponse,
  ChatMessage,
  Citation,
  UserProfile,
  checkBackendHealth,
  clearWorkspaceDocuments,
  deleteDocument,
  fetchCurrentUser,
  listDocuments,
  logoutUser,
  streamRagChat,
} from "@/lib/api";

const TOKEN_STORAGE_KEY = "rag_tenant_jwt";

export default function HomePage() {
  const { darkMode, toggleTheme } = useAnimatedTheme();
  const [bootstrapping, setBootstrapping] = useState(true);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);

  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);

  const [documents, setDocuments] = useState<string[]>([]);
  const [totalChunks, setTotalChunks] = useState(0);
  const [selectedDoc, setSelectedDoc] = useState<string | null>(null);
  const [pdfPage, setPdfPage] = useState(1);
  const [activeSnippet, setActiveSnippet] = useState<string | null>(null);

  const [viewMode, setViewMode] = useState<"split" | "chat">("split");
  const [showUploadModal, setShowUploadModal] = useState(false);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [scope, setScope] = useState<string>("__all__");

  const refreshDocuments = useCallback(
    async (activeToken: string, preferredDoc?: string) => {
      try {
        const res = await listDocuments(activeToken, scope === "__session__");
        setDocuments(res.documents);
        setTotalChunks(res.total_chunks);
        setSelectedDoc((prev) => {
          if (preferredDoc && res.documents.includes(preferredDoc)) {
            return preferredDoc;
          }
          if (prev && res.documents.includes(prev)) return prev;
          return res.documents[0] ?? null;
        });
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          localStorage.removeItem(TOKEN_STORAGE_KEY);
          setToken(null);
          setUser(null);
        }
      }
    },
    [scope]
  );

  // Initial health check + session restore (runs once on mount)
  useEffect(() => {
    let mounted = true;
    async function init() {
      try {
        // Fire health check without blocking auth screen if no token is saved
        checkBackendHealth().then((health) => {
          if (mounted) setBackendOnline(Boolean(health));
        });

        const savedToken = localStorage.getItem(TOKEN_STORAGE_KEY);
        if (savedToken) {
          try {
            const profile = await fetchCurrentUser(savedToken);
            if (!mounted) return;
            setToken(savedToken);
            setUser(profile);
            const docsRes = await listDocuments(savedToken, false);
            if (!mounted) return;
            setDocuments(docsRes.documents);
            setTotalChunks(docsRes.total_chunks);
            setSelectedDoc(docsRes.documents[0] ?? null);
          } catch (err) {
            if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
              localStorage.removeItem(TOKEN_STORAGE_KEY);
            }
          }
        }
      } finally {
        if (mounted) setBootstrapping(false);
      }
    }
    init();
    return () => {
      mounted = false;
    };
  }, []);

  // Refresh document list when switching between Workspace and Current Session scope
  useEffect(() => {
    if (!token) return;
    if (scope === "__all__" || scope === "__session__") {
      refreshDocuments(token);
    }
  }, [scope, token, refreshDocuments]);

  const handleAuthenticated = async (auth: AuthResponse) => {
    localStorage.setItem(TOKEN_STORAGE_KEY, auth.access_token);
    setToken(auth.access_token);
    setUser(auth.user);
    setMessages([]);
    setSelectedDoc(null);
    setPdfPage(1);
    setActiveSnippet(null);
    setScope("__all__");
    await refreshDocuments(auth.access_token);
  };

  const handleLogout = async () => {
    if (token) {
      await logoutUser(token);
    }
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(null);
    setDocuments([]);
    setTotalChunks(0);
    setMessages([]);
    setSelectedDoc(null);
    setActiveSnippet(null);
  };

  const handleUploaded = async (filename: string, replaced: boolean) => {
    if (!token) return;
    setShowUploadModal(false);
    if (replaced) {
      setMessages([]);
    }
    setPdfPage(1);
    setActiveSnippet(null);
    setViewMode("split");
    await refreshDocuments(token, filename);
  };

  const handleDeleteDoc = async (filename: string) => {
    if (!token) return;
    await deleteDocument(token, filename);
    setActiveSnippet(null);
    setPdfPage(1);
    await refreshDocuments(token);
  };

  const handleClearWorkspace = async () => {
    if (!token) return;
    await clearWorkspaceDocuments(token, scope === "__session__");
    setMessages([]);
    setActiveSnippet(null);
    setPdfPage(1);
    await refreshDocuments(token);
  };

  const handleSendMessage = async (query: string) => {
    if (!token || streaming) return;

    const historyForApi = messages.map((m) => ({
      role: m.role,
      content: m.content,
    }));

    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now() + 1}`;

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: query },
      { id: assistantMsgId, role: "assistant", content: "" },
    ]);
    setStreaming(true);

    const startedAt = performance.now();
    const sessionOnly = scope === "__session__";
    const targetDoc =
      scope !== "__all__" && scope !== "__session__" ? scope : null;

    try {
      await streamRagChat({
        token,
        query,
        targetDoc,
        chatHistory: historyForApi,
        sessionOnly,
        onMeta: (effectiveQuery) => {
          if (effectiveQuery && effectiveQuery !== query) {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, effectiveQuery } : m
              )
            );
          }
        },
        onToken: (tok) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId ? { ...m, content: m.content + tok } : m
            )
          );
        },
        onCitations: (citations) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId ? { ...m, citations } : m
            )
          );
        },
      });

      const elapsedSec = (performance.now() - startedAt) / 1000;
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId ? { ...m, elapsedSec } : m
        )
      );
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        await handleLogout();
        return;
      }
      const errText =
        err instanceof Error ? err.message : "Failed to generate response.";
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? { ...m, content: `**Error:** ${errText}` }
            : m
        )
      );
    } finally {
      setStreaming(false);
    }
  };

  const handleJumpToCitation = (cite: Citation) => {
    setSelectedDoc(cite.filename);
    setPdfPage(Math.max(1, cite.page || 1));
    setActiveSnippet(cite.content.slice(0, 280));
    setViewMode("split");
  };

  if (bootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-600 dark:bg-zinc-950 dark:text-zinc-400">
        <div className="flex items-center gap-3 text-sm">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Loading workspace...</span>
        </div>
      </div>
    );
  }

  if (!token || !user) {
    return (
      <AuthScreen
        backendOnline={backendOnline}
        darkMode={darkMode}
        onToggleTheme={toggleTheme}
        onAuthenticated={handleAuthenticated}
      />
    );
  }

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50 text-slate-900 dark:bg-zinc-950 dark:text-zinc-100">
      {/* Clean Top Header */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 py-2.5 backdrop-blur-sm dark:border-zinc-800 dark:bg-zinc-900/90 sm:px-6">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-200">
              <BookOpen className="h-3.5 w-3.5" />
            </div>
            <span>PDF Assistant</span>
          </div>

          <span className="hidden text-slate-300 dark:text-zinc-700 sm:inline">/</span>

          <div className="hidden items-center gap-2 text-xs text-slate-500 dark:text-zinc-400 sm:flex">
            <span className="font-medium text-slate-800 dark:text-zinc-200">
              {user.username}
            </span>
            <span className="text-slate-300 dark:text-zinc-700">·</span>
            <span>
              {documents.length} {documents.length === 1 ? "file" : "files"}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/about"
            className="hidden rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100 sm:inline-block"
          >
            About
          </Link>

          <div className="hidden items-center gap-1.5 text-xs text-slate-500 dark:text-zinc-400 md:flex">
            <span
              className={`h-2 w-2 rounded-full ${
                backendOnline ? "bg-emerald-500" : "bg-amber-500"
              }`}
            />
            <span>{backendOnline ? "Ready" : "Offline"}</span>
          </div>

          {documents.length > 0 && (
            <div className="flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-zinc-800 dark:bg-zinc-950">
              <button
                type="button"
                onClick={() => setViewMode("split")}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  viewMode === "split"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
                }`}
              >
                <Columns2 className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Split View</span>
              </button>
              <button
                type="button"
                onClick={() => setViewMode("chat")}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  viewMode === "chat"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
                }`}
              >
                <MessageSquare className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Full Chat</span>
              </button>
            </div>
          )}

          <button
            type="button"
            onClick={toggleTheme}
            className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 shadow-sm transition hover:bg-slate-100 hover:text-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
            title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
          >
            {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>

          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-sm transition hover:bg-slate-100 hover:text-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </header>

      {/* Main Workspace Area */}
      <main className="flex-1 overflow-hidden p-3 sm:p-4">
        {documents.length === 0 ? (
          <WorkspaceHome
            username={user.username}
            onOpenUpload={() => setShowUploadModal(true)}
          />
        ) : viewMode === "split" ? (
          <div className="grid h-full grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="h-full overflow-hidden lg:col-span-5">
              <DocumentViewer
                token={token}
                documents={documents}
                selectedDoc={selectedDoc}
                page={pdfPage}
                activeSnippet={activeSnippet}
                onSelectDoc={(doc) => {
                  setSelectedDoc(doc);
                  setPdfPage(1);
                  setActiveSnippet(null);
                }}
                onPageChange={(p) => {
                  setPdfPage(p);
                  setActiveSnippet(null);
                }}
                onDismissSnippet={() => setActiveSnippet(null)}
                onDeleteDoc={handleDeleteDoc}
              />
            </div>
            <div className="h-full overflow-hidden lg:col-span-7">
              <ChatWorkspace
                user={user}
                documents={documents}
                totalChunks={totalChunks}
                messages={messages}
                streaming={streaming}
                scope={scope}
                onScopeChange={setScope}
                onSendMessage={handleSendMessage}
                onJumpToCitation={handleJumpToCitation}
                onOpenUpload={() => setShowUploadModal(true)}
                onClearWorkspace={handleClearWorkspace}
              />
            </div>
          </div>
        ) : (
          <div className="mx-auto h-full max-w-4xl">
            <ChatWorkspace
              user={user}
              documents={documents}
              totalChunks={totalChunks}
              messages={messages}
              streaming={streaming}
              scope={scope}
              onScopeChange={setScope}
              onSendMessage={handleSendMessage}
              onJumpToCitation={handleJumpToCitation}
              onOpenUpload={() => setShowUploadModal(true)}
              onClearWorkspace={handleClearWorkspace}
            />
          </div>
        )}
      </main>

      {/* Upload Modal */}
      {showUploadModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="w-full max-w-xl">
            <UploadDropzone
              token={token}
              workspaceName={user.workspace_name}
              hasExistingDocs={documents.length > 0}
              onUploaded={handleUploaded}
              onClose={() => setShowUploadModal(false)}
            />
          </div>
        </div>
      )}
    </div>
  );
}
