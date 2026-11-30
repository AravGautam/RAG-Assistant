"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  UploadCloud,
  FileText,
  Loader2,
  AlertCircle,
  X,
  ArrowRight,
  Check,
  ShieldCheck,
  Database,
  ScanText,
} from "lucide-react";
import { uploadDocument } from "@/lib/api";

interface UploadDropzoneProps {
  token: string;
  workspaceName: string;
  hasExistingDocs: boolean;
  onUploaded: (filename: string, replaced: boolean) => void;
  onClose?: () => void;
}

const ACCEPTED_EXTS = ".pdf,.png,.jpg,.jpeg,.webp,.bmp,.tiff,.md,.markdown,.txt";

const INDEXING_STEPS = [
  {
    title: "Uploading document",
    detail: "Saving your file securely to your private workspace",
  },
  {
    title: "Reading text & visuals",
    detail: "Scanning pages, tables, and diagrams",
  },
  {
    title: "Organizing sections",
    detail: "Mapping content to exact page numbers",
  },
  {
    title: "Preparing search",
    detail: "Getting everything ready for your questions",
  },
];

export default function UploadDropzone({
  token,
  workspaceName,
  hasExistingDocs,
  onUploaded,
  onClose,
}: UploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [replaceExisting, setReplaceExisting] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [uploadPct, setUploadPct] = useState(0);
  const [elapsedMs, setElapsedMs] = useState(0);

  useEffect(() => {
    if (!uploading) {
      setElapsedMs(0);
      return;
    }
    const started = Date.now();
    const timer = setInterval(() => {
      setElapsedMs(Date.now() - started);
    }, 100);
    return () => clearInterval(timer);
  }, [uploading]);

  const handleFilePick = (file: File | undefined) => {
    if (!file) return;
    setError(null);
    setSelectedFile(file);
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setUploadPct(0);
    setError(null);
    try {
      const res = await uploadDocument(token, selectedFile, replaceExisting, (frac) => {
        setUploadPct(Math.round(frac * 100));
      });
      setUploadPct(100);
      onUploaded(res.filename, replaceExisting);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload document.");
      setUploading(false);
    }
  };

  const elapsedSec = elapsedMs / 1000;
  const transferDone = uploadPct >= 100;
  const processingPct = transferDone
    ? Math.min(94, 22 + Math.round(72 * (1 - Math.exp(-elapsedSec / 6))))
    : Math.round(uploadPct * 0.22);
  const displayPct = uploading ? Math.max(4, processingPct) : 0;

  const activeStepIdx = !transferDone
    ? 0
    : elapsedSec < 2.2
    ? 1
    : elapsedSec < 5.0
    ? 2
    : 3;

  if (uploading && selectedFile) {
    return (
      <div className="w-full rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900 sm:p-7">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-zinc-400">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-800 dark:text-zinc-200" />
              <span>Preparing {workspaceName}</span>
            </div>
            <h3 className="mt-1.5 truncate text-base font-semibold text-slate-900 dark:text-white">
              {selectedFile.name}
            </h3>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              {(selectedFile.size / 1024).toFixed(1)} KB · {elapsedSec.toFixed(1)}s elapsed
            </p>
          </div>
          <span className="shrink-0 rounded-md border border-slate-200 bg-slate-100 px-2.5 py-1 font-mono text-xs font-semibold text-slate-800 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-200">
            {displayPct}%
          </span>
        </div>

        {/* Progress bar */}
        <div className="mt-5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-zinc-800">
          <div
            className="h-full rounded-full bg-slate-900 transition-all duration-300 ease-out dark:bg-zinc-100"
            style={{ width: `${displayPct}%` }}
          />
        </div>

        {/* Pipeline steps */}
        <div className="mt-6 space-y-2.5">
          {INDEXING_STEPS.map((step, idx) => {
            const isDone = idx < activeStepIdx;
            const isCurrent = idx === activeStepIdx;
            return (
              <div
                key={step.title}
                className={`flex items-start gap-3 rounded-lg border px-3.5 py-2.5 transition ${
                  isCurrent
                    ? "border-slate-300 bg-slate-50 dark:border-zinc-700 dark:bg-zinc-950"
                    : isDone
                    ? "border-slate-200/80 bg-slate-50/60 dark:border-zinc-800/80 dark:bg-zinc-950/50"
                    : "border-transparent bg-slate-50/30 opacity-55 dark:bg-zinc-950/25"
                }`}
              >
                <div className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center">
                  {isDone ? (
                    <div className="flex h-4 w-4 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                      <Check className="h-3 w-3" />
                    </div>
                  ) : isCurrent ? (
                    <Loader2 className="h-4 w-4 animate-spin text-slate-900 dark:text-zinc-100" />
                  ) : (
                    <div className="h-2 w-2 rounded-full bg-slate-300 dark:bg-zinc-700" />
                  )}
                </div>
                <div className="min-w-0">
                  <div
                    className={`text-xs font-medium ${
                      isCurrent || isDone
                        ? "text-slate-900 dark:text-zinc-100"
                        : "text-slate-500 dark:text-zinc-400"
                    }`}
                  >
                    {step.title}
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-zinc-500">
                    {step.detail}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <p className="mt-5 text-center text-[11px] text-slate-500 dark:text-zinc-500">
          Charts, tables, and scanned pages are read automatically.
        </p>
      </div>
    );
  }

  return (
    <div className="w-full rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900 sm:p-7">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h3 className="text-base font-semibold text-slate-900 dark:text-white">
            Upload to {workspaceName}
          </h3>
          <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
            Add a document to start asking questions with page references.
          </p>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-900 dark:hover:bg-zinc-800 dark:hover:text-white"
            aria-label="Close upload dialog"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Drop area */}
      <div
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handleFilePick(e.dataTransfer.files?.[0]);
        }}
        className={`mt-5 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition ${
          dragging
            ? "border-slate-500 bg-slate-100 dark:border-zinc-400 dark:bg-zinc-800/40"
            : "border-slate-300 bg-slate-50 hover:border-slate-400 hover:bg-slate-100/70 dark:border-zinc-700 dark:bg-zinc-950/70 dark:hover:border-zinc-500 dark:hover:bg-zinc-950"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED_EXTS}
          className="hidden"
          onChange={(e) => handleFilePick(e.target.files?.[0])}
        />

        <div className="rounded-xl border border-slate-200 bg-white p-3 text-slate-700 shadow-sm dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
          <UploadCloud className="h-6 w-6" />
        </div>

        {selectedFile ? (
          <div className="mt-3 flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-800 shadow-sm dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200">
            <FileText className="h-4 w-4 text-slate-500 dark:text-zinc-400" />
            <span className="font-medium">{selectedFile.name}</span>
            <span className="text-slate-400 dark:text-zinc-500">
              ({(selectedFile.size / 1024).toFixed(1)} KB)
            </span>
          </div>
        ) : (
          <>
            <p className="mt-3 text-sm font-medium text-slate-700 dark:text-zinc-200">
              Drop a file here, or{" "}
              <span className="font-semibold text-slate-950 underline dark:text-white">
                browse
              </span>
            </p>
            <p className="mt-1 text-xs text-slate-500 dark:text-zinc-500">
              PDF, PNG, JPG, WEBP, Markdown, or TXT
            </p>
          </>
        )}
      </div>

      {!hasExistingDocs && (
        <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-3">
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600 dark:border-zinc-800 dark:bg-zinc-950/60 dark:text-zinc-400">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-slate-700 dark:text-zinc-300" />
            <span>Private to your account</span>
          </div>
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600 dark:border-zinc-800 dark:bg-zinc-950/60 dark:text-zinc-400">
            <ScanText className="h-3.5 w-3.5 shrink-0 text-slate-700 dark:text-zinc-300" />
            <span>Reads text &amp; diagrams</span>
          </div>
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600 dark:border-zinc-800 dark:bg-zinc-950/60 dark:text-zinc-400">
            <Database className="h-3.5 w-3.5 shrink-0 text-slate-700 dark:text-zinc-300" />
            <span>Instant page lookup</span>
          </div>
        </div>
      )}

      {hasExistingDocs && (
        <label className="mt-4 flex cursor-pointer items-center gap-2 text-xs text-slate-700 dark:text-zinc-300">
          <input
            type="checkbox"
            checked={replaceExisting}
            onChange={(e) => setReplaceExisting(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 bg-white text-slate-900 focus:ring-slate-500 dark:border-zinc-700 dark:bg-zinc-950"
          />
          <span>Replace my existing documents</span>
        </label>
      )}

      {error && (
        <div className="mt-4 flex items-start gap-2 rounded-lg border border-rose-300 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-500/40 dark:bg-rose-500/10 dark:text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-500 dark:text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      <div className="mt-5 flex items-center justify-end gap-2.5">
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
          >
            Cancel
          </button>
        )}
        <button
          type="button"
          onClick={handleUpload}
          disabled={!selectedFile}
          className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
        >
          <span>Upload &amp; Continue</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
