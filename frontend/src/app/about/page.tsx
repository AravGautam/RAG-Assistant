"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  BookOpen,
  Mail,
  Globe,
  Github,
  Linkedin,
  ExternalLink,
  Sun,
  Moon,
  Lock,
  Layers,
  FileSearch,
} from "lucide-react";
import { useAnimatedTheme } from "@/lib/theme";
import { TeamDeveloperItem, fetchPublicTeam } from "@/lib/api";

const DEFAULT_DEVELOPERS: TeamDeveloperItem[] = [
  {
    dev_id: "dev_arav_gautam",
    name: "Arav Gautam",
    initials: "AG",
    role: "Creative Developer & Full-Stack Engineer",
    email: "work.aravgautam@gmail.com",
    portfolio: "https://arav-portfolio-website.vercel.app/",
    github: "https://github.com/AravGautam/",
    linkedin: "https://www.linkedin.com/in/arav-gautam-007swerty2024/",
    bio: "Full-stack developer and CSE engineer focused on React, Node.js, AI/ML pipelines, and interactive high-performance web applications.",
    extra_links: [],
    order: 1,
  },
  {
    dev_id: "dev_gaurav_mishra",
    name: "Gaurav Mishra",
    initials: "GM",
    role: "Full Stack Developer & Software Engineer",
    email: "iamgauravmisra@gmail.com",
    portfolio: "https://iamgauravmisra.vercel.app/",
    github: "https://github.com/iamgauravmisra",
    linkedin: "https://www.linkedin.com/in/gaurav-mishra-8aa936288",
    bio: "B.Tech CSE engineer specializing in Python, React, React Native, Node.js, SQL, and intelligent document Q&A systems.",
    extra_links: [],
    order: 2,
  },
  {
    dev_id: "dev_anjali_mishra",
    name: "Anjali Mishra",
    initials: "AM",
    role: "Full-Stack & AI Engineer",
    email: "officialanjalimishra27@gmail.com",
    portfolio: "",
    github: "",
    linkedin: "https://www.linkedin.com/in/anjali-mishra-17a0922aa",
    bio: "Computer Science engineer focused on full-stack web development, clean user experiences, and AI-powered document workflows.",
    extra_links: [],
    order: 3,
  },
  {
    dev_id: "dev_riddhima_parihar",
    name: "Riddhima Singh Parihar",
    initials: "RP",
    role: "Full-Stack & AI Engineer",
    email: "pariharriddhima1907@gmail.com",
    portfolio: "",
    github: "",
    linkedin: "https://www.linkedin.com/in/riddhima-singh-parihar-51a411337",
    bio: "Computer Science engineer building scalable web applications, backend services, and intelligent knowledge assistants.",
    extra_links: [],
    order: 4,
  },
];

export default function AboutPage() {
  const { darkMode, toggleTheme } = useAnimatedTheme();
  const [developers, setDevelopers] = useState<TeamDeveloperItem[]>(DEFAULT_DEVELOPERS);

  useEffect(() => {
    let mounted = true;
    fetchPublicTeam()
      .then((list) => {
        if (mounted && Array.isArray(list)) {
          setDevelopers(list);
        }
      })
      .catch(() => {
        // Fallback silently to default developer cards if backend is offline
      });
    return () => {
      mounted = false;
    };
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-zinc-950 dark:text-zinc-100">
      <div className="mx-auto flex min-h-screen max-w-4xl flex-col justify-between px-6 py-8">
        {/* Top Bar */}
        <header className="flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-sm transition hover:bg-slate-100 hover:text-slate-900 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to App</span>
          </Link>

          <div className="flex items-center gap-3">
            <div className="hidden items-center gap-2 text-xs font-semibold text-slate-700 dark:text-zinc-300 sm:flex">
              <BookOpen className="h-4 w-4" />
              <span>PDF Assistant</span>
            </div>

            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 shadow-sm transition hover:bg-slate-100 hover:text-slate-900 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
              title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        {/* Main Content */}
        <main className="my-auto py-12">
          <div className="max-w-2xl">
            <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-4xl">
              About PDF Assistant
            </h1>
            <p className="mt-3 text-sm leading-relaxed text-slate-600 dark:text-zinc-400">
              PDF Assistant is a private document workspace designed to help users read,
              understand, and ask questions about PDFs, diagrams, images, and notes—with
              direct page references side-by-side.
            </p>
          </div>

          {/* Highlights */}
          <div className="mt-8 grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-zinc-800 dark:bg-zinc-900/75">
              <Lock className="h-4 w-4 text-slate-700 dark:text-zinc-300" />
              <h2 className="mt-2.5 text-sm font-semibold text-slate-900 dark:text-white">
                Private Workspaces
              </h2>
              <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-zinc-400">
                Every account keeps its own files and conversations separate from others.
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-zinc-800 dark:bg-zinc-900/75">
              <Layers className="h-4 w-4 text-slate-700 dark:text-zinc-300" />
              <h2 className="mt-2.5 text-sm font-semibold text-slate-900 dark:text-white">
                Text &amp; Visual Understanding
              </h2>
              <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-zinc-400">
                Reads standard text as well as charts, architecture diagrams, and scans.
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-zinc-800 dark:bg-zinc-900/75">
              <FileSearch className="h-4 w-4 text-slate-700 dark:text-zinc-300" />
              <h2 className="mt-2.5 text-sm font-semibold text-slate-900 dark:text-white">
                Verified Page Links
              </h2>
              <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-zinc-400">
                Jump directly to the cited page in your document to verify every answer.
              </p>
            </div>
          </div>

          {/* Developers Section */}
          <section className="mt-12">
            <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
              Developers
            </h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
              Built and maintained by the team behind this project.
            </p>

            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              {developers.map((dev) => {
                const portfolio = dev.portfolio?.trim();
                const github = dev.github?.trim();
                const linkedin = dev.linkedin?.trim();
                const email = dev.email?.trim();
                const extras = (dev.extra_links || []).filter(
                  (l) => l.label?.trim() && l.url?.trim()
                );
                const hasAnyLink = Boolean(
                  portfolio || github || linkedin || email || extras.length > 0
                );

                return (
                  <div
                    key={dev.dev_id}
                    className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-zinc-900/75"
                  >
                    <div>
                      <div className="flex items-center gap-3.5">
                        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-slate-200 bg-slate-100 text-sm font-bold text-slate-800 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100">
                          {dev.initials}
                        </div>
                        <div className="min-w-0">
                          <h3 className="truncate text-sm font-semibold text-slate-900 dark:text-white">
                            {dev.name}
                          </h3>
                          {dev.role?.trim() && (
                            <p className="truncate text-xs text-slate-500 dark:text-zinc-400">
                              {dev.role}
                            </p>
                          )}
                        </div>
                      </div>

                      {dev.bio?.trim() && (
                        <p className="mt-3.5 text-xs leading-relaxed text-slate-600 dark:text-zinc-400">
                          {dev.bio}
                        </p>
                      )}
                    </div>

                    {hasAnyLink && (
                      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3.5 dark:border-zinc-800">
                        {portfolio && (
                          <a
                            href={portfolio}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-950 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
                          >
                            <Globe className="h-3.5 w-3.5" />
                            <span>Portfolio</span>
                          </a>
                        )}
                        {github && (
                          <a
                            href={github}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-950 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
                          >
                            <Github className="h-3.5 w-3.5" />
                            <span>GitHub</span>
                          </a>
                        )}
                        {linkedin && (
                          <a
                            href={linkedin}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-950 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
                          >
                            <Linkedin className="h-3.5 w-3.5" />
                            <span>LinkedIn</span>
                          </a>
                        )}
                        {email && (
                          <a
                            href={`mailto:${email}`}
                            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-950 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
                          >
                            <Mail className="h-3.5 w-3.5" />
                            <span>Email</span>
                          </a>
                        )}
                        {extras.map((lnk, idx) => (
                          <a
                            key={`${lnk.label}-${idx}`}
                            href={lnk.url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-950 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                            <span>{lnk.label}</span>
                          </a>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        </main>

        <footer className="text-center text-xs text-slate-400 dark:text-zinc-500">
          PDF Assistant · Private Document Workspace
        </footer>
      </div>
    </div>
  );
}
