"use client";

import React from "react";
import Link from "next/link";
import {
  UploadCloud,
  ArrowRight,
  FileText,
  Search,
  Lock,
  Layers,
  Bookmark,
} from "lucide-react";
import BackgroundSnake from "@/components/BackgroundSnake";

interface WorkspaceHomeProps {
  username: string;
  onOpenUpload: () => void;
}

export default function WorkspaceHome({
  username,
  onOpenUpload,
}: WorkspaceHomeProps) {
  return (
    <div className="relative h-full overflow-y-auto">
      <BackgroundSnake />
      <div className="relative z-10 mx-auto flex min-h-full max-w-6xl items-center px-4 py-10 sm:px-8">
        <div className="grid w-full items-center gap-12 lg:grid-cols-12">
          {/* Left Column: Open Editorial Hero */}
          <div className="lg:col-span-6">
            <p className="text-xs font-medium uppercase tracking-widest text-slate-500 dark:text-zinc-500">
              Welcome, {username}
            </p>

            <h1 className="mt-3 text-4xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-5xl sm:leading-[1.1]">
              Understand any document in seconds.
            </h1>

            <p className="mt-4 max-w-lg text-base leading-relaxed text-slate-600 dark:text-zinc-400">
              Drop in a PDF, diagram, image, or note. Summarize long files, ask
              follow-up questions, and jump straight to the exact page behind
              every answer.
            </p>

            {/* Primary CTA Row */}
            <div className="mt-7 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onOpenUpload}
                className="inline-flex items-center gap-2.5 rounded-lg bg-slate-900 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
              >
                <UploadCloud className="h-4 w-4" />
                <span>Upload &amp; Summarize</span>
                <ArrowRight className="h-4 w-4" />
              </button>

              <Link
                href="/about"
                className="inline-flex items-center rounded-lg border border-slate-300 bg-white px-4 py-3 text-xs font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-950 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
              >
                About the Team
              </Link>
            </div>

            {/* Clean 3-Step Flow */}
            <div className="mt-10 grid grid-cols-3 gap-4 border-t border-slate-200 pt-6 dark:border-zinc-800">
              <div>
                <div className="font-mono text-xs font-semibold text-slate-400 dark:text-zinc-500">
                  01
                </div>
                <div className="mt-1 text-xs font-semibold text-slate-900 dark:text-zinc-100">
                  Upload a file
                </div>
                <div className="mt-0.5 text-[11px] leading-snug text-slate-500 dark:text-zinc-400">
                  PDF, image, Markdown, or text
                </div>
              </div>
              <div>
                <div className="font-mono text-xs font-semibold text-slate-400 dark:text-zinc-500">
                  02
                </div>
                <div className="mt-1 text-xs font-semibold text-slate-900 dark:text-zinc-100">
                  Ask or summarize
                </div>
                <div className="mt-0.5 text-[11px] leading-snug text-slate-500 dark:text-zinc-400">
                  Reads both text and visuals
                </div>
              </div>
              <div>
                <div className="font-mono text-xs font-semibold text-slate-400 dark:text-zinc-500">
                  03
                </div>
                <div className="mt-1 text-xs font-semibold text-slate-900 dark:text-zinc-100">
                  Verify on page
                </div>
                <div className="mt-0.5 text-[11px] leading-snug text-slate-500 dark:text-zinc-400">
                  Click references to jump
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: Live Dual-Pane Workspace Preview */}
          <div className="lg:col-span-6">
            <div className="rounded-2xl border border-slate-200/90 bg-white/85 p-4 shadow-sm backdrop-blur-md dark:border-zinc-800/90 dark:bg-zinc-900/80">
              {/* Mock window header */}
              <div className="flex items-center justify-between border-b border-slate-100 pb-3 dark:border-zinc-800">
                <div className="flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-zinc-300">
                  <FileText className="h-3.5 w-3.5 text-slate-400 dark:text-zinc-500" />
                  <span>Workspace Preview</span>
                </div>
                <span className="inline-flex items-center gap-1 text-[11px] text-emerald-600 dark:text-emerald-400">
                  <Lock className="h-3 w-3" />
                  Private
                </span>
              </div>

              {/* Split mockup */}
              <div className="mt-3.5 grid gap-3 sm:grid-cols-12">
                {/* Mini Document Pane */}
                <div className="rounded-xl border border-slate-200 bg-slate-50/90 p-3 dark:border-zinc-800 dark:bg-zinc-950/90 sm:col-span-5">
                  <div className="flex items-center justify-between text-[10px] font-medium text-slate-500 dark:text-zinc-500">
                    <span>report.pdf</span>
                    <span>Page 3</span>
                  </div>
                  <div className="mt-3 space-y-2">
                    <div className="h-2 w-3/4 rounded bg-slate-200 dark:bg-zinc-800" />
                    <div className="h-2 w-full rounded bg-slate-200 dark:bg-zinc-800" />
                    <div className="rounded border-l-2 border-amber-500 bg-amber-500/15 px-2 py-1.5">
                      <div className="flex items-center gap-1 text-[10px] font-medium text-amber-700 dark:text-amber-300">
                        <Bookmark className="h-2.5 w-2.5" />
                        <span>Highlighted source</span>
                      </div>
                      <div className="mt-1 h-1.5 w-5/6 rounded bg-amber-500/30" />
                    </div>
                    <div className="h-2 w-4/5 rounded bg-slate-200 dark:bg-zinc-800" />
                    <div className="mt-2 flex h-12 items-center justify-center rounded-lg border border-dashed border-slate-300 text-[10px] text-slate-400 dark:border-zinc-800 dark:text-zinc-600">
                      <Layers className="mr-1 h-3 w-3" /> Diagram
                    </div>
                  </div>
                </div>

                {/* Mini Chat Pane */}
                <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/90 p-3 dark:border-zinc-800 dark:bg-zinc-950/90 sm:col-span-7">
                  <div className="space-y-2.5">
                    <div className="ml-auto w-4/5 rounded-lg bg-slate-900 px-2.5 py-1.5 text-[11px] text-white dark:bg-zinc-100 dark:text-zinc-950">
                      Summarize the system architecture on page 3.
                    </div>

                    <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-[11px] leading-relaxed text-slate-700 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
                      <p>
                        The document outlines a modular workflow that reads both
                        written sections and embedded diagrams, returning answers
                        with direct page links.
                      </p>
                      <div className="mt-2 flex items-center justify-between border-t border-slate-100 pt-2 dark:border-zinc-800">
                        <span className="text-[10px] text-slate-400 dark:text-zinc-500">
                          Source 1 · report.pdf
                        </span>
                        <span className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200">
                          <Search className="h-2.5 w-2.5" />
                          P.3
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="mt-3 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[10px] text-slate-400 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-500">
                    Ask a follow-up question...
                  </div>
                </div>
              </div>

              {/* Subtle bottom capabilities */}
              <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-slate-500 dark:text-zinc-400">
                <span>Supports PDF, PNG, JPG, WEBP, Markdown &amp; TXT</span>
                <span>One-click report export</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
