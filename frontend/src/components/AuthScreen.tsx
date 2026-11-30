"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  BookOpen,
  Lock,
  Layers,
  FileSearch,
  ArrowRight,
  AlertCircle,
  Loader2,
  Sun,
  Moon,
} from "lucide-react";
import { AuthResponse, loginUser, registerUser } from "@/lib/api";

interface AuthScreenProps {
  backendOnline: boolean | null;
  darkMode: boolean;
  onToggleTheme: (e: React.MouseEvent<HTMLElement>) => void;
  onAuthenticated: (auth: AuthResponse) => void;
}

export default function AuthScreen({
  backendOnline,
  darkMode,
  onToggleTheme,
  onAuthenticated,
}: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (mode === "register") {
      if (username.trim().length < 2) {
        setError("Name must be at least 2 characters.");
        return;
      }
      if (password.length < 6) {
        setError("Password must be at least 6 characters.");
        return;
      }
      if (password !== confirmPassword) {
        setError("Passwords do not match.");
        return;
      }
    }

    setLoading(true);
    try {
      const auth =
        mode === "login"
          ? await loginUser({ email: email.trim(), password })
          : await registerUser({
              username: username.trim(),
              email: email.trim(),
              password,
              workspace_name: workspaceName.trim() || undefined,
            });
      onAuthenticated(auth);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-zinc-950 dark:text-zinc-100">
      <div className="mx-auto flex min-h-screen max-w-5xl flex-col justify-between px-6 py-8">
        {/* Minimal Header */}
        <header className="flex items-center justify-between">
          <div className="flex items-center gap-2.5 text-sm font-semibold text-slate-900 dark:text-zinc-100">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-800 shadow-sm dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100">
              <BookOpen className="h-4 w-4" />
            </div>
            <span>PDF Assistant</span>
          </div>

          <div className="flex items-center gap-3">
            <Link
              href="/about"
              className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-200/70 hover:text-slate-900 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
            >
              About
            </Link>

            <div className="flex items-center gap-2 text-xs text-slate-600 dark:text-zinc-400">
              <span
                className={`h-2 w-2 rounded-full ${
                  backendOnline === true
                    ? "bg-emerald-500"
                    : backendOnline === false
                    ? "bg-amber-500"
                    : "bg-zinc-500"
                }`}
              />
              <span>
                {backendOnline === true
                  ? "Ready"
                  : backendOnline === false
                  ? "Offline"
                  : "Connecting..."}
              </span>
            </div>

            <button
              type="button"
              onClick={onToggleTheme}
              className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 shadow-sm transition hover:bg-slate-100 hover:text-slate-900 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
              title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        {/* Main 2-column layout */}
        <main className="my-auto grid items-center gap-12 py-10 lg:grid-cols-12">
          {/* Left Copy */}
          <div className="space-y-6 lg:col-span-6">
            <div>
              <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-4xl">
                Ask questions about your documents, privately.
              </h1>
              <p className="mt-3 text-sm leading-relaxed text-slate-600 dark:text-zinc-400">
                Upload PDFs, images, and notes into your personal workspace and get
                clear answers with links straight to the exact page.
              </p>
            </div>

            <div className="space-y-3 border-t border-slate-200 pt-5 dark:border-zinc-800">
              <div className="flex items-start gap-3">
                <div className="mt-0.5 rounded-lg border border-slate-200 bg-white p-2 text-slate-700 shadow-sm dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200">
                  <Lock className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
                    Private Workspace
                  </h3>
                  <p className="mt-0.5 text-xs leading-relaxed text-slate-600 dark:text-zinc-400">
                    Your uploaded files and conversations stay completely private to
                    your account.
                  </p>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <div className="mt-0.5 rounded-lg border border-slate-200 bg-white p-2 text-slate-700 shadow-sm dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200">
                  <Layers className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
                    Understands Text &amp; Visuals
                  </h3>
                  <p className="mt-0.5 text-xs leading-relaxed text-slate-600 dark:text-zinc-400">
                    Reads written pages as well as diagrams, charts, tables, and
                    scanned documents.
                  </p>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <div className="mt-0.5 rounded-lg border border-slate-200 bg-white p-2 text-slate-700 shadow-sm dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200">
                  <FileSearch className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
                    Side-by-Side Page References
                  </h3>
                  <p className="mt-0.5 text-xs leading-relaxed text-slate-600 dark:text-zinc-400">
                    Click any source reference in an answer to jump right to that page
                    in your document.
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Right Auth Card */}
          <div className="lg:col-span-6">
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900/75 sm:p-7">
              <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
                {mode === "login" ? "Sign in" : "Create account"}
              </h2>
              <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
                {mode === "login"
                  ? "Access your saved documents and conversations."
                  : "Set up your personal document workspace in seconds."}
              </p>

              {/* Mode switcher */}
              <div className="mt-5 grid grid-cols-2 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-zinc-800 dark:bg-zinc-950">
                <button
                  type="button"
                  onClick={() => {
                    setMode("login");
                    setError(null);
                  }}
                  className={`rounded-md py-1.5 text-xs font-medium transition ${
                    mode === "login"
                      ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-white"
                      : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode("register");
                    setError(null);
                  }}
                  className={`rounded-md py-1.5 text-xs font-medium transition ${
                    mode === "register"
                      ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-white"
                      : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
                  }`}
                >
                  Create Account
                </button>
              </div>

              {error && (
                <div className="mt-4 flex items-start gap-2 rounded-lg border border-rose-300 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-500/40 dark:bg-rose-500/10 dark:text-rose-200">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-500 dark:text-rose-400" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
                {mode === "register" && (
                  <>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-zinc-300">
                        Your Name
                      </label>
                      <input
                        type="text"
                        required
                        value={username}
                        onChange={(e) => setUsername(e.target.value)}
                        placeholder="Arav Gupta"
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder-slate-400 outline-none transition focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder-zinc-500 dark:focus:border-zinc-500"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-zinc-300">
                        Workspace Name{" "}
                        <span className="text-slate-400 dark:text-zinc-500">(optional)</span>
                      </label>
                      <input
                        type="text"
                        value={workspaceName}
                        onChange={(e) => setWorkspaceName(e.target.value)}
                        placeholder="Study Notes"
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder-slate-400 outline-none transition focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder-zinc-500 dark:focus:border-zinc-500"
                      />
                    </div>
                  </>
                )}

                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-zinc-300">
                    Email
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder-slate-400 outline-none transition focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder-zinc-500 dark:focus:border-zinc-500"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-zinc-300">
                    Password
                  </label>
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={
                      mode === "register" ? "At least 6 characters" : "Enter your password"
                    }
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder-slate-400 outline-none transition focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder-zinc-500 dark:focus:border-zinc-500"
                  />
                </div>

                {mode === "register" && (
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-zinc-300">
                      Confirm Password
                    </label>
                    <input
                      type="password"
                      required
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Re-enter your password"
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder-slate-400 outline-none transition focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder-zinc-500 dark:focus:border-zinc-500"
                    />
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading}
                  className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
                >
                  {loading ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      <span>
                        {mode === "login" ? "Signing in..." : "Creating workspace..."}
                      </span>
                    </>
                  ) : (
                    <>
                      <span>{mode === "login" ? "Sign In" : "Create Account"}</span>
                      <ArrowRight className="h-4 w-4" />
                    </>
                  )}
                </button>
              </form>
            </div>
          </div>
        </main>

        <footer className="flex items-center justify-center gap-4 text-xs text-slate-400 dark:text-zinc-500">
          <span>Private Document Workspace</span>
          <span>·</span>
          <Link href="/about" className="hover:text-slate-700 dark:hover:text-zinc-300">
            About the Developers
          </Link>
        </footer>
      </div>
    </div>
  );
}
