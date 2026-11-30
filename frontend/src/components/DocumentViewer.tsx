"use client";

import React, { useEffect, useState } from "react";
import {
  FileText,
  ChevronLeft,
  ChevronRight,
  Trash2,
  ExternalLink,
  Bookmark,
  X,
  Image as ImageIcon,
} from "lucide-react";
import { fetchRawDocumentText, getRawDocumentUrl } from "@/lib/api";

interface DocumentViewerProps {
  token: string;
  documents: string[];
  selectedDoc: string | null;
  page: number;
  activeSnippet: string | null;
  onSelectDoc: (filename: string) => void;
  onPageChange: (page: number) => void;
  onDismissSnippet: () => void;
  onDeleteDoc: (filename: string) => void;
}

export default function DocumentViewer({
  token,
  documents,
  selectedDoc,
  page,
  activeSnippet,
  onSelectDoc,
  onPageChange,
  onDismissSnippet,
  onDeleteDoc,
}: DocumentViewerProps) {
  const [textContent, setTextContent] = useState<string | null>(null);
  const [textError, setTextError] = useState<string | null>(null);
  const [pageInput, setPageInput] = useState<string>(String(page));

  useEffect(() => {
    setPageInput(String(page));
  }, [page]);

  const docName = selectedDoc || documents[0] || "";
  const ext = docName.split(".").pop()?.toLowerCase() || "";
  const isPdf = ext === "pdf";
  const isImage = ["png", "jpg", "jpeg", "webp", "bmp", "tiff"].includes(ext);
  const isText = ["md", "markdown", "txt", "text"].includes(ext);

  useEffect(() => {
    let cancelled = false;
    if (!docName || !isText) {
      setTextContent(null);
      setTextError(null);
      return;
    }
    fetchRawDocumentText(docName, token)
      .then((txt) => {
        if (!cancelled) {
          setTextContent(txt);
          setTextError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setTextError(err instanceof Error ? err.message : "Failed to load file.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [docName, isText, token]);

  if (!docName) {
    return (
      <div className="flex h-full items-center justify-center rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500 shadow-sm dark:border-zinc-800 dark:bg-zinc-900/70 dark:text-zinc-400">
        No document selected.
      </div>
    );
  }

  const rawUrl = getRawDocumentUrl(docName, token, isPdf ? page : undefined);

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-900/70">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/90 px-3.5 py-2.5 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          {isImage ? (
            <ImageIcon className="h-4 w-4 shrink-0 text-slate-500 dark:text-zinc-400" />
          ) : (
            <FileText className="h-4 w-4 shrink-0 text-slate-500 dark:text-zinc-400" />
          )}

          {documents.length > 1 ? (
            <select
              value={docName}
              onChange={(e) => onSelectDoc(e.target.value)}
              className="max-w-xs truncate rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 outline-none focus:border-slate-500 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-200"
            >
              {documents.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          ) : (
            <span className="truncate text-xs font-semibold text-slate-800 dark:text-zinc-200">
              {docName}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {isPdf && (
            <div className="flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-1.5 py-0.5 dark:border-zinc-800 dark:bg-zinc-950">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => onPageChange(Math.max(1, page - 1))}
                className="rounded p-1 text-slate-600 transition hover:bg-slate-100 disabled:opacity-35 dark:text-zinc-300 dark:hover:bg-zinc-800"
                title="Previous page"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const parsed = parseInt(pageInput, 10);
                  if (!Number.isNaN(parsed) && parsed >= 1) {
                    onPageChange(parsed);
                  }
                }}
                className="flex items-center gap-1 text-xs text-slate-700 dark:text-zinc-300"
              >
                <span className="text-slate-400 dark:text-zinc-500">P.</span>
                <input
                  type="number"
                  min={1}
                  value={pageInput}
                  onChange={(e) => setPageInput(e.target.value)}
                  className="w-10 rounded bg-slate-100 px-1 py-0.5 text-center text-xs text-slate-900 outline-none focus:ring-1 focus:ring-slate-400 dark:bg-zinc-900 dark:text-zinc-100"
                />
              </form>
              <button
                type="button"
                onClick={() => onPageChange(page + 1)}
                className="rounded p-1 text-slate-600 transition hover:bg-slate-100 dark:text-zinc-300 dark:hover:bg-zinc-800"
                title="Next page"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          <a
            href={rawUrl}
            target="_blank"
            rel="noreferrer"
            className="rounded-lg border border-slate-300 bg-white p-1.5 text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-white"
            title="Open document in new tab"
          >
            <ExternalLink className="h-3.5 w-3.5" />
          </a>

          <button
            type="button"
            onClick={() => onDeleteDoc(docName)}
            className="rounded-lg border border-slate-300 bg-white p-1.5 text-slate-500 transition hover:border-rose-300 hover:bg-rose-50 hover:text-rose-600 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-400 dark:hover:border-rose-500/40 dark:hover:bg-rose-500/10 dark:hover:text-rose-300"
            title={`Remove ${docName}`}
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Focused Citation Banner */}
      {activeSnippet && (
        <div className="flex items-start justify-between gap-2 border-b border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          <div className="flex items-start gap-2">
            <Bookmark className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600 dark:text-amber-400" />
            <div>
              <span className="font-semibold">Page {page}: </span>
              <span className="italic">&ldquo;{activeSnippet}&rdquo;</span>
            </div>
          </div>
          <button
            type="button"
            onClick={onDismissSnippet}
            className="rounded p-0.5 text-amber-700/70 hover:bg-amber-200/60 dark:text-amber-300/70 dark:hover:bg-amber-500/20"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Document body */}
      <div className="relative flex-1 overflow-auto bg-slate-100 dark:bg-zinc-950">
        {isPdf && (
          <iframe
            key={`${docName}-p${page}`}
            src={rawUrl}
            title={docName}
            className="h-full min-h-[600px] w-full border-0"
          />
        )}

        {isImage && (
          <div className="flex h-full items-center justify-center p-4">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={rawUrl}
              alt={docName}
              className="max-h-full max-w-full rounded-lg border border-slate-200 object-contain shadow-sm dark:border-zinc-800"
            />
          </div>
        )}

        {isText && (
          <div className="p-5">
            {textError ? (
              <p className="text-xs text-rose-600 dark:text-rose-300">{textError}</p>
            ) : textContent === null ? (
              <p className="text-xs text-slate-500 dark:text-zinc-400">Loading document...</p>
            ) : (
              <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-slate-800 dark:text-zinc-200">
                {textContent}
              </pre>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
