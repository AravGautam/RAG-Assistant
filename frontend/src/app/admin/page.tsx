"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Shield,
  Lock,
  Unlock,
  KeyRound,
  RefreshCw,
  Users,
  Activity,
  Trash2,
  Ban,
  CheckCircle2,
  Eraser,
  Search,
  Eye,
  EyeOff,
  Sun,
  Moon,
  AlertTriangle,
  Loader2,
  X,
  Database,
  ChevronLeft,
  ChevronRight,
  CalendarClock,
  Code2,
  Plus,
  Pencil,
  Globe,
  Github,
  Linkedin,
  Mail,
  ExternalLink,
} from "lucide-react";
import { useAnimatedTheme } from "@/lib/theme";
import {
  AdminOverviewResponse,
  AdminUserItem,
  ApiError,
  TeamCustomLink,
  TeamDeveloperItem,
  adminChangePin,
  adminCleanTenantEmbeddings,
  adminClearEndedSessions,
  adminCreateTeamDeveloper,
  adminDeleteTeamDeveloper,
  adminDeleteUser,
  adminFetchOverview,
  adminLoginWithPin,
  adminRevokeSession,
  adminSetUserSuspended,
  adminUpdateTeamDeveloper,
} from "@/lib/api";

const ADMIN_TOKEN_KEY = "rag_admin_jwt";
const ALPHANUMERIC_PIN_RE = /^[A-Za-z0-9]{4}$/;
const PAGE_SIZE = 10;

function toLocalDateTimeInputValue(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

function formatTimestamp(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}

export default function HiddenAdminPage() {
  const { darkMode, toggleTheme } = useAnimatedTheme();

  const [adminToken, setAdminToken] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);

  // PIN gate popup state
  const [pinInput, setPinInput] = useState("");
  const [showPin, setShowPin] = useState(false);
  const [unlocking, setUnlocking] = useState(false);
  const [pinError, setPinError] = useState<string | null>(null);

  // Dashboard state
  const [overview, setOverview] = useState<AdminOverviewResponse | null>(null);
  const [loadingData, setLoadingData] = useState(false);
  const [activeTab, setActiveTab] = useState<"users" | "logins" | "team">("users");
  const [searchQuery, setSearchQuery] = useState("");
  const [loginStateFilter, setLoginStateFilter] = useState<"all" | "active" | "ended">("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [usersPage, setUsersPage] = useState(1);
  const [loginsPage, setLoginsPage] = useState(1);
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  // Change PIN modal state
  const [showChangePin, setShowChangePin] = useState(false);
  const [currentPin, setCurrentPin] = useState("");
  const [newPin, setNewPin] = useState("");
  const [confirmPin, setConfirmPin] = useState("");
  const [pinChangeMsg, setPinChangeMsg] = useState<string | null>(null);
  const [changingPin, setChangingPin] = useState(false);

  // Clean embeddings confirmation modal
  const [cleanTarget, setCleanTarget] = useState<AdminUserItem | null>(null);
  const [cleanClearFiles, setCleanClearFiles] = useState(true);

  // Delete user confirmation modal
  const [deleteTarget, setDeleteTarget] = useState<AdminUserItem | null>(null);

  // About Team editor modal state
  const [editingDev, setEditingDev] = useState<TeamDeveloperItem | null>(null);
  const [isNewDev, setIsNewDev] = useState(false);
  const [devName, setDevName] = useState("");
  const [devInitials, setDevInitials] = useState("");
  const [devRole, setDevRole] = useState("");
  const [devEmail, setDevEmail] = useState("");
  const [devPortfolio, setDevPortfolio] = useState("");
  const [devGithub, setDevGithub] = useState("");
  const [devLinkedin, setDevLinkedin] = useState("");
  const [devBio, setDevBio] = useState("");
  const [devExtraLinks, setDevExtraLinks] = useState<TeamCustomLink[]>([]);
  const [devFormError, setDevFormError] = useState<string | null>(null);
  const [savingDev, setSavingDev] = useState(false);

  const loadOverview = useCallback(async (tok: string) => {
    setLoadingData(true);
    try {
      const data = await adminFetchOverview(tok);
      setOverview(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        sessionStorage.removeItem(ADMIN_TOKEN_KEY);
        setAdminToken(null);
        setOverview(null);
        setPinError("Admin session expired. Please enter your PIN.");
      } else {
        setBanner({
          type: "err",
          text: err instanceof Error ? err.message : "Failed to load admin overview.",
        });
      }
    } finally {
      setLoadingData(false);
    }
  }, []);

  useEffect(() => {
    const saved = sessionStorage.getItem(ADMIN_TOKEN_KEY);
    if (saved) {
      setAdminToken(saved);
      loadOverview(saved).finally(() => setBooting(false));
    } else {
      setBooting(false);
    }
  }, [loadOverview]);

  const handleUnlock = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = pinInput.trim();
    if (!ALPHANUMERIC_PIN_RE.test(cleaned)) {
      setPinError("Enter a 4-character alphanumeric PIN (A-Z, a-z, 0-9).");
      return;
    }
    if (unlocking) return;
    setPinError(null);
    setUnlocking(true);
    try {
      const res = await adminLoginWithPin(cleaned);
      sessionStorage.setItem(ADMIN_TOKEN_KEY, res.access_token);
      setAdminToken(res.access_token);
      setPinInput("");
      await loadOverview(res.access_token);
    } catch (err) {
      setPinError(
        err instanceof Error ? err.message : "Failed to verify admin PIN."
      );
    } finally {
      setUnlocking(false);
    }
  };

  const handleLock = () => {
    sessionStorage.removeItem(ADMIN_TOKEN_KEY);
    setAdminToken(null);
    setOverview(null);
    setPinInput("");
    setPinError(null);
    setBanner(null);
  };

  const handleToggleSuspend = async (u: AdminUserItem) => {
    if (!adminToken || busyKey) return;
    setBusyKey(`suspend:${u.user_id}`);
    setBanner(null);
    try {
      const res = await adminSetUserSuspended(adminToken, u.user_id, u.is_active);
      setBanner({ type: "ok", text: res.message });
      await loadOverview(adminToken);
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to update user status.",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleConfirmCleanEmbeddings = async () => {
    if (!adminToken || !cleanTarget || busyKey) return;
    setBusyKey(`clean:${cleanTarget.tenant_id}`);
    setBanner(null);
    try {
      const res = await adminCleanTenantEmbeddings(
        adminToken,
        cleanTarget.tenant_id,
        cleanClearFiles
      );
      setBanner({ type: "ok", text: res.message });
      setCleanTarget(null);
      await loadOverview(adminToken);
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to clean tenant embeddings.",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleConfirmDeleteUser = async () => {
    if (!adminToken || !deleteTarget || busyKey) return;
    setBusyKey(`delete:${deleteTarget.user_id}`);
    setBanner(null);
    try {
      const res = await adminDeleteUser(adminToken, deleteTarget.user_id);
      setBanner({ type: "ok", text: res.message });
      setDeleteTarget(null);
      await loadOverview(adminToken);
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to delete user.",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleRevokeSession = async (sessionId: string) => {
    if (!adminToken || busyKey) return;
    setBusyKey(`sess:${sessionId}`);
    setBanner(null);
    try {
      await adminRevokeSession(adminToken, sessionId);
      setBanner({ type: "ok", text: `Session '${sessionId}' revoked.` });
      await loadOverview(adminToken);
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to revoke session.",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleClearEndedSessions = async () => {
    if (!adminToken || busyKey) return;
    setBusyKey("clear-ended");
    setBanner(null);
    try {
      const res = await adminClearEndedSessions(adminToken);
      setBanner({ type: "ok", text: res.message });
      await loadOverview(adminToken);
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to clear ended logs.",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleChangePinSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!adminToken || changingPin) return;
    setPinChangeMsg(null);

    const trimmedNew = newPin.trim();
    if (!ALPHANUMERIC_PIN_RE.test(trimmedNew)) {
      setPinChangeMsg(
        "New PIN must be exactly 4 alphanumeric characters (A-Z, a-z, 0-9)."
      );
      return;
    }
    if (trimmedNew !== confirmPin.trim()) {
      setPinChangeMsg("New PIN and confirmation do not match.");
      return;
    }

    setChangingPin(true);
    try {
      const res = await adminChangePin(adminToken, currentPin.trim(), trimmedNew);
      sessionStorage.setItem(ADMIN_TOKEN_KEY, res.access_token);
      setAdminToken(res.access_token);
      setShowChangePin(false);
      setCurrentPin("");
      setNewPin("");
      setConfirmPin("");
      setBanner({
        type: "ok",
        text: "Admin alphanumeric PIN updated successfully.",
      });
    } catch (err) {
      setPinChangeMsg(
        err instanceof Error ? err.message : "Failed to update admin PIN."
      );
    } finally {
      setChangingPin(false);
    }
  };

  const openDevEditor = (dev?: TeamDeveloperItem) => {
    setDevFormError(null);
    if (dev) {
      setIsNewDev(false);
      setEditingDev(dev);
      setDevName(dev.name);
      setDevInitials(dev.initials);
      setDevRole(dev.role || "");
      setDevEmail(dev.email || "");
      setDevPortfolio(dev.portfolio || "");
      setDevGithub(dev.github || "");
      setDevLinkedin(dev.linkedin || "");
      setDevBio(dev.bio || "");
      setDevExtraLinks(
        (dev.extra_links || []).map((l) => ({ label: l.label, url: l.url }))
      );
    } else {
      setIsNewDev(true);
      setEditingDev(null);
      setDevName("");
      setDevInitials("");
      setDevRole("Full-Stack & AI Engineer");
      setDevEmail("");
      setDevPortfolio("");
      setDevGithub("");
      setDevLinkedin("");
      setDevBio("");
      setDevExtraLinks([]);
    }
  };

  const closeDevEditor = () => {
    setEditingDev(null);
    setIsNewDev(false);
    setDevFormError(null);
  };

  const handleSaveDeveloper = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!adminToken || savingDev) return;
    if (!devName.trim()) {
      setDevFormError("Developer name is required.");
      return;
    }

    setSavingDev(true);
    setDevFormError(null);
    const payload = {
      name: devName.trim(),
      initials: devInitials.trim() || undefined,
      role: devRole.trim(),
      email: devEmail.trim(),
      portfolio: devPortfolio.trim(),
      github: devGithub.trim(),
      linkedin: devLinkedin.trim(),
      bio: devBio.trim(),
      extra_links: devExtraLinks
        .map((l) => ({ label: l.label.trim(), url: l.url.trim() }))
        .filter((l) => l.label && l.url),
      order: editingDev?.order,
    };

    try {
      if (isNewDev) {
        await adminCreateTeamDeveloper(adminToken, payload);
        setBanner({ type: "ok", text: `Added developer '${payload.name}' to /about.` });
      } else if (editingDev) {
        await adminUpdateTeamDeveloper(adminToken, editingDev.dev_id, payload);
        setBanner({ type: "ok", text: `Updated developer '${payload.name}'.` });
      }
      closeDevEditor();
      await loadOverview(adminToken);
    } catch (err) {
      setDevFormError(
        err instanceof Error ? err.message : "Failed to save developer profile."
      );
    } finally {
      setSavingDev(false);
    }
  };

  const handleDeleteDeveloper = async (dev: TeamDeveloperItem) => {
    if (!adminToken || busyKey) return;
    setBusyKey(`dev:${dev.dev_id}`);
    setBanner(null);
    try {
      await adminDeleteTeamDeveloper(adminToken, dev.dev_id);
      setBanner({ type: "ok", text: `Removed '${dev.name}' from /about.` });
      await loadOverview(adminToken);
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to remove developer.",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const filteredUsers = useMemo(() => {
    const list = overview?.users || [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (u) =>
        u.username.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q) ||
        u.tenant_id.toLowerCase().includes(q) ||
        u.workspace_name.toLowerCase().includes(q)
    );
  }, [overview, searchQuery]);

  const filteredSessions = useMemo(() => {
    const list = overview?.sessions || [];
    const q = searchQuery.trim().toLowerCase();
    const fromMs = dateFrom ? new Date(dateFrom).getTime() : null;
    const toMs = dateTo ? new Date(dateTo).getTime() : null;

    return list.filter((s) => {
      if (loginStateFilter === "active" && !s.active) return false;
      if (loginStateFilter === "ended" && s.active) return false;

      if (fromMs !== null || toMs !== null) {
        if (!s.created_at) return false;
        const createdMs = new Date(s.created_at).getTime();
        if (Number.isNaN(createdMs)) return false;
        if (fromMs !== null && !Number.isNaN(fromMs) && createdMs < fromMs) return false;
        if (toMs !== null && !Number.isNaN(toMs) && createdMs > toMs) return false;
      }

      if (!q) return true;
      return (
        s.email.toLowerCase().includes(q) ||
        s.username.toLowerCase().includes(q) ||
        s.tenant_id.toLowerCase().includes(q) ||
        s.session_id.toLowerCase().includes(q) ||
        s.ip_address.toLowerCase().includes(q)
      );
    });
  }, [overview, searchQuery, loginStateFilter, dateFrom, dateTo]);

  useEffect(() => {
    setUsersPage(1);
    setLoginsPage(1);
  }, [searchQuery, loginStateFilter, dateFrom, dateTo]);

  const usersTotalPages = Math.max(1, Math.ceil(filteredUsers.length / PAGE_SIZE));
  const safeUsersPage = Math.min(usersPage, usersTotalPages);
  const pagedUsers = useMemo(() => {
    const start = (safeUsersPage - 1) * PAGE_SIZE;
    return filteredUsers.slice(start, start + PAGE_SIZE);
  }, [filteredUsers, safeUsersPage]);

  const loginsTotalPages = Math.max(1, Math.ceil(filteredSessions.length / PAGE_SIZE));
  const safeLoginsPage = Math.min(loginsPage, loginsTotalPages);
  const pagedSessions = useMemo(() => {
    const start = (safeLoginsPage - 1) * PAGE_SIZE;
    return filteredSessions.slice(start, start + PAGE_SIZE);
  }, [filteredSessions, safeLoginsPage]);

  if (booting) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-600 dark:bg-zinc-950 dark:text-zinc-400">
        <Loader2 className="h-5 w-5 animate-spin" />
      </div>
    );
  }

  // PIN Popup Gate when not unlocked
  if (!adminToken) {
    return (
      <div className="relative flex min-h-screen items-center justify-center bg-slate-100 p-4 dark:bg-zinc-950">
        <button
          type="button"
          onClick={toggleTheme}
          className="fixed right-4 top-4 rounded-lg border border-slate-200 bg-white p-2 text-slate-600 shadow-sm transition hover:bg-slate-100 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300"
          title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
        >
          {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>

        {/* Centered Popup Modal */}
        <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-zinc-800 dark:bg-zinc-900">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white">
            <Lock className="h-5 w-5" />
          </div>

          <div className="mt-4 text-center">
            <h1 className="text-lg font-bold tracking-tight text-slate-900 dark:text-white">
              Admin Verification
            </h1>
            <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
              Enter your 4-character alphanumeric admin PIN to unlock the console.
            </p>
          </div>

          <form onSubmit={handleUnlock} className="mt-5 space-y-4">
            <div>
              <label
                htmlFor="admin-pin-input"
                className="block text-xs font-medium text-slate-700 dark:text-zinc-300"
              >
                Admin PIN (4 chars)
              </label>
              <div className="relative mt-1.5">
                <input
                  id="admin-pin-input"
                  type={showPin ? "text" : "password"}
                  autoFocus
                  autoComplete="off"
                  value={pinInput}
                  onChange={(e) => setPinInput(e.target.value.replace(/[^A-Za-z0-9]/g, "").slice(0, 4))}
                  placeholder="••••"
                  minLength={4}
                  maxLength={4}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 pr-10 text-center font-mono text-base tracking-[0.45em] text-slate-900 placeholder-slate-400 outline-none transition focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white dark:placeholder-zinc-600 dark:focus:border-zinc-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPin((v) => !v)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 dark:text-zinc-500 dark:hover:text-zinc-300"
                  aria-label={showPin ? "Hide PIN" : "Show PIN"}
                >
                  {showPin ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {pinError && (
              <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900/60 dark:bg-red-950/50 dark:text-red-300">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{pinError}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={unlocking || pinInput.trim().length !== 4}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
            >
              {unlocking ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Verifying...</span>
                </>
              ) : (
                <>
                  <Unlock className="h-4 w-4" />
                  <span>Unlock Console</span>
                </>
              )}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-zinc-950 dark:text-zinc-100">
      {/* Admin Top Bar */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur-sm dark:border-zinc-800 dark:bg-zinc-900/90 sm:px-6">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-slate-900 text-white dark:border-zinc-700 dark:bg-zinc-100 dark:text-zinc-950">
              <Shield className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight">Admin Control Plane</h1>
              <p className="text-[11px] text-slate-500 dark:text-zinc-400">
                Users, Logins, Suspensions &amp; Tenant Embeddings
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => adminToken && loadOverview(adminToken)}
              disabled={loadingData}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingData ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>

            <button
              type="button"
              onClick={() => {
                setPinChangeMsg(null);
                setShowChangePin(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800"
            >
              <KeyRound className="h-3.5 w-3.5" />
              <span>Change PIN</span>
            </button>

            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 transition hover:bg-slate-100 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800"
              title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
            >
              {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>

            <button
              type="button"
              onClick={handleLock}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-slate-800 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
            >
              <Lock className="h-3.5 w-3.5" />
              <span>Lock</span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {banner && (
          <div
            className={`mb-5 flex items-center justify-between rounded-xl border px-4 py-3 text-xs font-medium ${
              banner.type === "ok"
                ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300"
                : "border-red-200 bg-red-50 text-red-800 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300"
            }`}
          >
            <span>{banner.text}</span>
            <button
              type="button"
              onClick={() => setBanner(null)}
              className="ml-3 opacity-70 hover:opacity-100"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {/* Summary Cards */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {[
            { label: "Total Users", value: overview?.total_users ?? 0 },
            { label: "Active Users", value: overview?.active_users ?? 0 },
            { label: "Suspended", value: overview?.suspended_users ?? 0 },
            { label: "Active Logins", value: overview?.active_sessions ?? 0 },
            { label: "Text Chunks", value: overview?.total_chunks ?? 0 },
            { label: "Image Vectors", value: overview?.total_images ?? 0 },
          ].map((stat) => (
            <div
              key={stat.label}
              className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-zinc-800 dark:bg-zinc-900/80"
            >
              <div className="text-[11px] font-medium text-slate-500 dark:text-zinc-400">
                {stat.label}
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-slate-900 dark:text-white">
                {stat.value}
              </div>
            </div>
          ))}
        </div>

        {/* Tabs + Search */}
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-zinc-800 dark:bg-zinc-900">
            <button
              type="button"
              onClick={() => setActiveTab("users")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === "users"
                  ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-white"
                  : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
              }`}
            >
              <Users className="h-3.5 w-3.5" />
              <span>Users &amp; Tenants ({overview?.total_users ?? 0})</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("logins")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === "logins"
                  ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-white"
                  : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
              }`}
            >
              <Activity className="h-3.5 w-3.5" />
              <span>All Logins ({overview?.sessions.length ?? 0})</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("team")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === "team"
                  ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-white"
                  : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
              }`}
            >
              <Code2 className="h-3.5 w-3.5" />
              <span>About Team ({overview?.team?.length ?? 0})</span>
            </button>
          </div>

          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter email, tenant ID, or IP..."
              className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-8 pr-3 text-xs text-slate-900 placeholder-slate-400 outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100 dark:placeholder-zinc-500 dark:focus:border-zinc-500"
            />
          </div>
        </div>

        {/* Users & Tenants Table */}
        {activeTab === "users" ? (
          <div className="mt-4 overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-zinc-800 dark:bg-zinc-900/80">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:border-zinc-800 dark:bg-zinc-950/60 dark:text-zinc-400">
                  <tr>
                    <th className="px-4 py-3">User / Workspace</th>
                    <th className="px-4 py-3">Tenant ID</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Embeddings &amp; Docs</th>
                    <th className="px-4 py-3">Last Login</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-zinc-800">
                  {filteredUsers.length === 0 ? (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-4 py-10 text-center text-slate-500 dark:text-zinc-400"
                      >
                        {loadingData ? "Loading users..." : "No matching users found."}
                      </td>
                    </tr>
                  ) : (
                    pagedUsers.map((u) => (
                      <tr
                        key={u.user_id}
                        className="transition hover:bg-slate-50/70 dark:hover:bg-zinc-950/40"
                      >
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900 dark:text-white">
                            {u.username}
                          </div>
                          <div className="text-[11px] text-slate-500 dark:text-zinc-400">
                            {u.email}
                          </div>
                          <div className="mt-0.5 text-[10px] text-slate-400 dark:text-zinc-500">
                            {u.workspace_name}
                          </div>
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-slate-600 dark:text-zinc-300">
                          <div>{u.tenant_id}</div>
                          <div className="text-[10px] text-slate-400 dark:text-zinc-500">
                            {u.active_sessions} active sess
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          {u.is_active ? (
                            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                              <CheckCircle2 className="h-3 w-3" />
                              Active
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300">
                              <Ban className="h-3 w-3" />
                              Suspended
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px]">
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-zinc-800">
                              {u.document_count} docs
                            </span>
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-zinc-800">
                              {u.chunk_count} chunks
                            </span>
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-zinc-800">
                              {u.image_count} imgs
                            </span>
                          </div>
                        </td>
                        <td className="px-4 py-3 text-[11px] text-slate-500 dark:text-zinc-400">
                          {formatTimestamp(u.last_login_at || u.created_at)}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex items-center justify-end gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                setCleanClearFiles(true);
                                setCleanTarget(u);
                              }}
                              disabled={Boolean(busyKey)}
                              title="Clean tenant embeddings"
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-200 dark:hover:bg-zinc-800"
                            >
                              <Eraser className="h-3 w-3" />
                              <span>Clean Embeddings</span>
                            </button>

                            <button
                              type="button"
                              onClick={() => handleToggleSuspend(u)}
                              disabled={Boolean(busyKey)}
                              className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition disabled:opacity-50 ${
                                u.is_active
                                  ? "border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-300 dark:hover:bg-amber-950"
                                  : "border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300 dark:hover:bg-emerald-950"
                              }`}
                            >
                              <Ban className="h-3 w-3" />
                              <span>{u.is_active ? "Suspend" : "Unsuspend"}</span>
                            </button>

                            <button
                              type="button"
                              onClick={() => setDeleteTarget(u)}
                              disabled={Boolean(busyKey)}
                              className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] font-medium text-red-700 transition hover:bg-red-100 disabled:opacity-50 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300 dark:hover:bg-red-950"
                            >
                              <Trash2 className="h-3 w-3" />
                              <span>Delete</span>
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            {filteredUsers.length > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 px-4 py-3 text-[11px] text-slate-500 dark:border-zinc-800 dark:text-zinc-400">
                <span>
                  Showing {(safeUsersPage - 1) * PAGE_SIZE + 1}–
                  {Math.min(safeUsersPage * PAGE_SIZE, filteredUsers.length)} of{" "}
                  {filteredUsers.length} user(s)
                </span>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    disabled={safeUsersPage <= 1}
                    onClick={() => setUsersPage((p) => Math.max(1, p - 1))}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium hover:bg-slate-100 disabled:opacity-40 dark:border-zinc-800 dark:hover:bg-zinc-800"
                  >
                    <ChevronLeft className="h-3 w-3" />
                    <span>Prev</span>
                  </button>
                  {Array.from({ length: usersTotalPages }, (_, i) => i + 1).map((pageNum) => (
                    <button
                      key={pageNum}
                      type="button"
                      onClick={() => setUsersPage(pageNum)}
                      className={`min-w-[26px] rounded-md px-2 py-1 font-mono text-[11px] font-semibold transition ${
                        pageNum === safeUsersPage
                          ? "bg-slate-900 text-white dark:bg-zinc-100 dark:text-zinc-950"
                          : "border border-slate-200 hover:bg-slate-100 dark:border-zinc-800 dark:hover:bg-zinc-800"
                      }`}
                    >
                      {pageNum}
                    </button>
                  ))}
                  <button
                    type="button"
                    disabled={safeUsersPage >= usersTotalPages}
                    onClick={() => setUsersPage((p) => Math.min(usersTotalPages, p + 1))}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium hover:bg-slate-100 disabled:opacity-40 dark:border-zinc-800 dark:hover:bg-zinc-800"
                  >
                    <span>Next</span>
                    <ChevronRight className="h-3 w-3" />
                  </button>
                </div>
              </div>
            )}
          </div>
        ) : activeTab === "logins" ? (
          /* All Logins / Sessions Table */
          <div className="mt-4 space-y-3">
            {/* Date, Time & State Filter Bar */}
            <div className="flex flex-wrap items-end justify-between gap-3 rounded-xl border border-slate-200 bg-white p-3.5 dark:border-zinc-800 dark:bg-zinc-900/80">
              <div className="flex flex-wrap items-end gap-3">
                <div>
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-zinc-500">
                    State
                  </div>
                  <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-zinc-800 dark:bg-zinc-950">
                    {(["all", "active", "ended"] as const).map((st) => (
                      <button
                        key={st}
                        type="button"
                        onClick={() => setLoginStateFilter(st)}
                        className={`rounded-md px-2.5 py-1 text-[11px] font-medium capitalize transition ${
                          loginStateFilter === st
                            ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-white"
                            : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
                        }`}
                      >
                        {st}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-zinc-500">
                    <CalendarClock className="h-3 w-3" />
                    <span>From (Date &amp; Time)</span>
                  </label>
                  <input
                    type="datetime-local"
                    value={dateFrom}
                    onChange={(e) => setDateFrom(e.target.value)}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] text-slate-900 outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100 dark:focus:border-zinc-500"
                  />
                </div>

                <div>
                  <label className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-zinc-500">
                    <CalendarClock className="h-3 w-3" />
                    <span>To (Date &amp; Time)</span>
                  </label>
                  <input
                    type="datetime-local"
                    value={dateTo}
                    onChange={(e) => setDateTo(e.target.value)}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] text-slate-900 outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100 dark:focus:border-zinc-500"
                  />
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      const now = new Date();
                      const oneHourAgo = new Date(now.getTime() - 60 * 60 * 1000);
                      setDateFrom(toLocalDateTimeInputValue(oneHourAgo));
                      setDateTo(toLocalDateTimeInputValue(now));
                    }}
                    className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800"
                  >
                    Last 1h
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      const now = new Date();
                      const startOfDay = new Date(
                        now.getFullYear(),
                        now.getMonth(),
                        now.getDate(),
                        0,
                        0
                      );
                      setDateFrom(toLocalDateTimeInputValue(startOfDay));
                      setDateTo(toLocalDateTimeInputValue(now));
                    }}
                    className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800"
                  >
                    Today
                  </button>
                  {(dateFrom || dateTo || loginStateFilter !== "all" || searchQuery) && (
                    <button
                      type="button"
                      onClick={() => {
                        setDateFrom("");
                        setDateTo("");
                        setLoginStateFilter("all");
                        setSearchQuery("");
                      }}
                      className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-[11px] font-medium text-slate-500 hover:bg-slate-100 dark:border-zinc-800 dark:text-zinc-400 dark:hover:bg-zinc-800"
                    >
                      Clear Filters
                    </button>
                  )}
                </div>
              </div>

              <button
                type="button"
                onClick={handleClearEndedSessions}
                disabled={Boolean(busyKey)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-[11px] font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800"
              >
                <Eraser className="h-3 w-3" />
                <span>Clear Ended Logs</span>
              </button>
            </div>

            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-zinc-800 dark:bg-zinc-900/80">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:border-zinc-800 dark:bg-zinc-950/60 dark:text-zinc-400">
                    <tr>
                      <th className="px-4 py-3">Account</th>
                      <th className="px-4 py-3">Session / Tenant</th>
                      <th className="px-4 py-3">State</th>
                      <th className="px-4 py-3">IP &amp; Client</th>
                      <th className="px-4 py-3">Signed In</th>
                      <th className="px-4 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-zinc-800">
                    {pagedSessions.length === 0 ? (
                      <tr>
                        <td
                          colSpan={6}
                          className="px-4 py-10 text-center text-slate-500 dark:text-zinc-400"
                        >
                          No login sessions match the current filters.
                        </td>
                      </tr>
                    ) : (
                      pagedSessions.map((s) => (
                        <tr
                          key={s.session_id}
                          className="transition hover:bg-slate-50/70 dark:hover:bg-zinc-950/40"
                        >
                          <td className="px-4 py-3">
                            <div className="font-semibold text-slate-900 dark:text-white">
                              {s.username || "User"}
                            </div>
                            <div className="text-[11px] text-slate-500 dark:text-zinc-400">
                              {s.email}
                            </div>
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px] text-slate-600 dark:text-zinc-300">
                            <div>{s.session_id}</div>
                            <div className="text-[10px] text-slate-400 dark:text-zinc-500">
                              {s.tenant_id}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            {s.active ? (
                              <span className="inline-flex items-center rounded-full bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                                Active
                              </span>
                            ) : (
                              <span className="inline-flex items-center rounded-full bg-slate-200/80 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-zinc-800 dark:text-zinc-400">
                                {s.revoked_by === "admin" ? "Revoked by Admin" : "Ended"}
                              </span>
                            )}
                          </td>
                          <td className="max-w-xs px-4 py-3 text-[11px] text-slate-500 dark:text-zinc-400">
                            <div className="font-mono">{s.ip_address || "—"}</div>
                            <div className="truncate text-[10px] text-slate-400 dark:text-zinc-500">
                              {s.user_agent || "—"}
                            </div>
                          </td>
                          <td className="px-4 py-3 text-[11px] text-slate-500 dark:text-zinc-400">
                            {formatTimestamp(s.created_at)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {s.active ? (
                              <button
                                type="button"
                                onClick={() => handleRevokeSession(s.session_id)}
                                disabled={Boolean(busyKey)}
                                className="rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-800 transition hover:bg-amber-100 disabled:opacity-50 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-300"
                              >
                                Revoke
                              </button>
                            ) : (
                              <span className="text-[11px] text-slate-400 dark:text-zinc-600">
                                —
                              </span>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              {/* Logins Pagination Footer */}
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 px-4 py-3 text-[11px] text-slate-500 dark:border-zinc-800 dark:text-zinc-400">
                <span>
                  {filteredSessions.length === 0
                    ? "0 results"
                    : `Showing ${(safeLoginsPage - 1) * PAGE_SIZE + 1}–${Math.min(
                        safeLoginsPage * PAGE_SIZE,
                        filteredSessions.length
                      )} of ${filteredSessions.length}`}{" "}
                  · Auto-caps at 5 pages (50 newest logs)
                </span>

                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    disabled={safeLoginsPage <= 1}
                    onClick={() => setLoginsPage((p) => Math.max(1, p - 1))}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium hover:bg-slate-100 disabled:opacity-40 dark:border-zinc-800 dark:hover:bg-zinc-800"
                  >
                    <ChevronLeft className="h-3 w-3" />
                    <span>Prev</span>
                  </button>
                  {Array.from({ length: loginsTotalPages }, (_, i) => i + 1).map((pageNum) => (
                    <button
                      key={pageNum}
                      type="button"
                      onClick={() => setLoginsPage(pageNum)}
                      className={`min-w-[26px] rounded-md px-2 py-1 font-mono text-[11px] font-semibold transition ${
                        pageNum === safeLoginsPage
                          ? "bg-slate-900 text-white dark:bg-zinc-100 dark:text-zinc-950"
                          : "border border-slate-200 hover:bg-slate-100 dark:border-zinc-800 dark:hover:bg-zinc-800"
                      }`}
                    >
                      {pageNum}
                    </button>
                  ))}
                  <button
                    type="button"
                    disabled={safeLoginsPage >= loginsTotalPages}
                    onClick={() => setLoginsPage((p) => Math.min(loginsTotalPages, p + 1))}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium hover:bg-slate-100 disabled:opacity-40 dark:border-zinc-800 dark:hover:bg-zinc-800"
                  >
                    <span>Next</span>
                    <ChevronRight className="h-3 w-3" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        ) : (
          /* About Team Editor Tab */
          <div className="mt-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900/80">
              <div>
                <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                  About Page Developers &amp; Links
                </h2>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
                  Add, edit, or clear developer links. Only non-empty links appear on{" "}
                  <code className="font-mono">/about</code>.
                </p>
              </div>
              <button
                type="button"
                onClick={() => openDevEditor()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-slate-800 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add Developer</span>
              </button>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              {(overview?.team || []).map((dev) => {
                const extras = (dev.extra_links || []).filter(
                  (l) => l.label?.trim() && l.url?.trim()
                );
                return (
                  <div
                    key={dev.dev_id}
                    className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900/80"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex items-center gap-3">
                          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-slate-200 bg-slate-100 text-xs font-bold text-slate-800 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100">
                            {dev.initials}
                          </div>
                          <div>
                            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                              {dev.name}
                            </h3>
                            <p className="text-xs text-slate-500 dark:text-zinc-400">
                              {dev.role || "Developer"}
                            </p>
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => openDevEditor(dev)}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 transition hover:bg-slate-100 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-200 dark:hover:bg-zinc-800"
                          >
                            <Pencil className="h-3 w-3" />
                            <span>Edit</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteDeveloper(dev)}
                            disabled={Boolean(busyKey)}
                            className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2 py-1 text-[11px] font-medium text-red-700 transition hover:bg-red-100 disabled:opacity-50 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300"
                            title="Remove developer"
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        </div>
                      </div>

                      {dev.bio && (
                        <p className="mt-3 text-xs leading-relaxed text-slate-600 dark:text-zinc-400">
                          {dev.bio}
                        </p>
                      )}
                    </div>

                    <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-3 dark:border-zinc-800">
                      {dev.portfolio?.trim() && (
                        <span className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300">
                          <Globe className="h-3 w-3" />
                          Portfolio
                        </span>
                      )}
                      {dev.github?.trim() && (
                        <span className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300">
                          <Github className="h-3 w-3" />
                          GitHub
                        </span>
                      )}
                      {dev.linkedin?.trim() && (
                        <span className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300">
                          <Linkedin className="h-3 w-3" />
                          LinkedIn
                        </span>
                      )}
                      {dev.email?.trim() && (
                        <span className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300">
                          <Mail className="h-3 w-3" />
                          {dev.email}
                        </span>
                      )}
                      {extras.map((lnk, idx) => (
                        <span
                          key={`${lnk.label}-${idx}`}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300"
                        >
                          <ExternalLink className="h-3 w-3" />
                          {lnk.label}
                        </span>
                      ))}
                      {!dev.portfolio?.trim() &&
                        !dev.github?.trim() &&
                        !dev.linkedin?.trim() &&
                        !dev.email?.trim() &&
                        extras.length === 0 && (
                          <span className="text-[11px] italic text-slate-400 dark:text-zinc-500">
                            No links added yet
                          </span>
                        )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </main>

      {/* Change Admin PIN Modal */}
      {showChangePin && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-zinc-800 dark:bg-zinc-900">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                Change Admin PIN
              </h2>
              <button
                type="button"
                onClick={() => setShowChangePin(false)}
                className="text-slate-400 hover:text-slate-700 dark:hover:text-zinc-200"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
              Use exactly 4 alphanumeric characters (letters &amp; numbers, e.g. A9x2).
            </p>

            <form onSubmit={handleChangePinSubmit} className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300">
                  Current PIN
                </label>
                <input
                  type="password"
                  value={currentPin}
                  onChange={(e) => setCurrentPin(e.target.value.replace(/[^A-Za-z0-9]/g, "").slice(0, 4))}
                  required
                  minLength={4}
                  maxLength={4}
                  placeholder="••••"
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-sm tracking-[0.3em] outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300">
                  New 4-Char Alphanumeric PIN
                </label>
                <input
                  type="password"
                  value={newPin}
                  onChange={(e) => setNewPin(e.target.value.replace(/[^A-Za-z0-9]/g, "").slice(0, 4))}
                  required
                  placeholder="e.g. A9x2"
                  minLength={4}
                  maxLength={4}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-sm tracking-[0.3em] outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300">
                  Confirm New PIN
                </label>
                <input
                  type="password"
                  value={confirmPin}
                  onChange={(e) => setConfirmPin(e.target.value.replace(/[^A-Za-z0-9]/g, "").slice(0, 4))}
                  required
                  placeholder="••••"
                  minLength={4}
                  maxLength={4}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-sm tracking-[0.3em] outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                />
              </div>

              {pinChangeMsg && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900/60 dark:bg-red-950/50 dark:text-red-300">
                  {pinChangeMsg}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowChangePin(false)}
                  className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={changingPin}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-950"
                >
                  {changingPin && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  <span>Save PIN</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Clean Tenant Embeddings Confirmation Modal */}
      {cleanTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-zinc-800 dark:bg-zinc-900">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-800 dark:bg-zinc-800 dark:text-zinc-100">
                <Database className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                  Clean Tenant Embeddings
                </h2>
                <p className="text-xs text-slate-500 dark:text-zinc-400">
                  {cleanTarget.email} ({cleanTarget.tenant_id})
                </p>
              </div>
            </div>

            <p className="mt-4 text-xs leading-relaxed text-slate-600 dark:text-zinc-300">
              This will purge <strong>{cleanTarget.chunk_count} text chunks</strong> and{" "}
              <strong>{cleanTarget.image_count} CLIP image embeddings</strong> from ChromaDB and
              clear the in-memory BM25 index for this tenant.
            </p>

            <label className="mt-4 flex items-center gap-2 text-xs text-slate-700 dark:text-zinc-300">
              <input
                type="checkbox"
                checked={cleanClearFiles}
                onChange={(e) => setCleanClearFiles(e.target.checked)}
                className="rounded border-slate-300 dark:border-zinc-700"
              />
              <span>Also delete raw files &amp; MongoDB document records</span>
            </label>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setCleanTarget(null)}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-800"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmCleanEmbeddings}
                disabled={Boolean(busyKey)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-950"
              >
                {busyKey?.startsWith("clean:") && (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                )}
                <span>Purge Embeddings</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete User Confirmation Modal */}
      {deleteTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-zinc-800 dark:bg-zinc-900">
            <h2 className="text-sm font-bold text-red-600 dark:text-red-400">
              Permanently Delete User?
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-600 dark:text-zinc-300">
              You are about to delete <strong>{deleteTarget.email}</strong> (tenant{" "}
              <code className="font-mono">{deleteTarget.tenant_id}</code>). This removes the user,
              all login sessions, all uploaded files, and all vector/image embeddings. This action
              cannot be undone.
            </p>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-800"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDeleteUser}
                disabled={Boolean(busyKey)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-4 py-2 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50"
              >
                {busyKey?.startsWith("delete:") && (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                )}
                <span>Delete User</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Add / Edit About Team Developer Modal */}
      {(isNewDev || editingDev) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm">
          <div className="my-auto w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-zinc-800 dark:bg-zinc-900">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                {isNewDev ? "Add Developer" : `Edit ${editingDev?.name}`}
              </h2>
              <button
                type="button"
                onClick={closeDevEditor}
                className="text-slate-400 hover:text-slate-700 dark:hover:text-zinc-200"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
              Leave any link blank to hide its button on <code className="font-mono">/about</code>.
            </p>

            <form onSubmit={handleSaveDeveloper} className="mt-4 space-y-3">
              <div className="grid grid-cols-3 gap-3">
                <div className="col-span-2">
                  <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300">
                    Name *
                  </label>
                  <input
                    type="text"
                    required
                    value={devName}
                    onChange={(e) => setDevName(e.target.value)}
                    placeholder="Anjali Mishra"
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300">
                    Initials
                  </label>
                  <input
                    type="text"
                    maxLength={4}
                    value={devInitials}
                    onChange={(e) => setDevInitials(e.target.value.toUpperCase())}
                    placeholder="Auto"
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-xs uppercase outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300">
                  Role
                </label>
                <input
                  type="text"
                  value={devRole}
                  onChange={(e) => setDevRole(e.target.value)}
                  placeholder="Full-Stack & AI Engineer"
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300">
                  Bio
                </label>
                <textarea
                  rows={2}
                  value={devBio}
                  onChange={(e) => setDevBio(e.target.value)}
                  placeholder="Short bio shown on the developer card..."
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                />
              </div>

              <div className="space-y-2 border-t border-slate-100 pt-3 dark:border-zinc-800">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
                  Contact &amp; Social Links
                </div>

                {[
                  { label: "Email", value: devEmail, setter: setDevEmail, placeholder: "name@gmail.com" },
                  { label: "LinkedIn", value: devLinkedin, setter: setDevLinkedin, placeholder: "https://www.linkedin.com/in/..." },
                  { label: "GitHub", value: devGithub, setter: setDevGithub, placeholder: "https://github.com/..." },
                  { label: "Portfolio", value: devPortfolio, setter: setDevPortfolio, placeholder: "https://..." },
                ].map((field) => (
                  <div key={field.label} className="flex items-center gap-2">
                    <span className="w-16 shrink-0 text-[11px] font-medium text-slate-600 dark:text-zinc-400">
                      {field.label}
                    </span>
                    <input
                      type="text"
                      value={field.value}
                      onChange={(e) => field.setter(e.target.value)}
                      placeholder={field.placeholder}
                      className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                    />
                    {field.value && (
                      <button
                        type="button"
                        onClick={() => field.setter("")}
                        title={`Remove ${field.label}`}
                        className="rounded-md border border-slate-200 p-1.5 text-slate-400 hover:bg-slate-100 hover:text-red-600 dark:border-zinc-800 dark:hover:bg-zinc-800"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    )}
                  </div>
                ))}

                {/* Custom Extra Links */}
                <div className="pt-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-medium text-slate-600 dark:text-zinc-400">
                      Custom Links
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setDevExtraLinks((prev) => [...prev, { label: "", url: "" }])
                      }
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-800"
                    >
                      <Plus className="h-3 w-3" />
                      <span>Add Link</span>
                    </button>
                  </div>

                  {devExtraLinks.length > 0 && (
                    <div className="mt-2 space-y-2">
                      {devExtraLinks.map((lnk, idx) => (
                        <div key={idx} className="flex items-center gap-2">
                          <input
                            type="text"
                            value={lnk.label}
                            onChange={(e) =>
                              setDevExtraLinks((prev) =>
                                prev.map((item, i) =>
                                  i === idx ? { ...item, label: e.target.value } : item
                                )
                              )
                            }
                            placeholder="Label (e.g. Resume)"
                            className="w-32 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                          />
                          <input
                            type="text"
                            value={lnk.url}
                            onChange={(e) =>
                              setDevExtraLinks((prev) =>
                                prev.map((item, i) =>
                                  i === idx ? { ...item, url: e.target.value } : item
                                )
                              )
                            }
                            placeholder="https://..."
                            className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs outline-none focus:border-slate-900 dark:border-zinc-800 dark:bg-zinc-950 dark:text-white"
                          />
                          <button
                            type="button"
                            onClick={() =>
                              setDevExtraLinks((prev) => prev.filter((_, i) => i !== idx))
                            }
                            className="rounded-md border border-slate-200 p-1.5 text-slate-400 hover:bg-slate-100 hover:text-red-600 dark:border-zinc-800 dark:hover:bg-zinc-800"
                            title="Remove custom link"
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {devFormError && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900/60 dark:bg-red-950/50 dark:text-red-300">
                  {devFormError}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={closeDevEditor}
                  className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingDev}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-950"
                >
                  {savingDev && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  <span>{isNewDev ? "Add Developer" : "Save Changes"}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
