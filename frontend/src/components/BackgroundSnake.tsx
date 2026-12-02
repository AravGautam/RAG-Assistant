"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { RotateCcw, Trophy } from "lucide-react";

type Point = { x: number; y: number };
type Direction = "UP" | "DOWN" | "LEFT" | "RIGHT";

const CELL_SIZE = 24;
const TICK_MS = 105;
const BEST_SCORE_KEY = "rag_snake_best_score";
const INITIAL_LENGTH = 7;
const MAX_AUTO_LENGTH = 15;
const MANUAL_IDLE_TIMEOUT_MS = 30000;

const OPPOSITE: Record<Direction, Direction> = {
  UP: "DOWN",
  DOWN: "UP",
  LEFT: "RIGHT",
  RIGHT: "LEFT",
};

function spawnFood(
  cols: number,
  rows: number,
  occupied: Point[]
): Point {
  const taken = new Set(occupied.map((p) => `${p.x},${p.y}`));
  for (let attempt = 0; attempt < 60; attempt++) {
    const x = Math.floor(Math.random() * Math.max(4, cols));
    const y = Math.floor(Math.random() * Math.max(4, rows));
    if (!taken.has(`${x},${y}`)) return { x, y };
  }
  return {
    x: Math.floor(cols / 2),
    y: Math.floor(rows / 2),
  };
}

function buildInitialSnake(cols: number, rows: number): Point[] {
  const startY = Math.max(2, Math.floor(rows * 0.22));
  const startX = Math.max(INITIAL_LENGTH, Math.floor(cols * 0.25));
  return Array.from({ length: INITIAL_LENGTH }, (_, i) => ({
    x: (startX - i + cols) % cols,
    y: startY,
  }));
}

export default function BackgroundSnake() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const [isDark, setIsDark] = useState(false);
  const [score, setScore] = useState(0);
  const [bestScore, setBestScore] = useState(0);
  const [manualMode, setManualMode] = useState(false);

  const gridRef = useRef({ cols: 48, rows: 28, width: 1200, height: 700 });
  const snakeRef = useRef<Point[]>(buildInitialSnake(48, 28));
  const dirRef = useRef<Direction>("RIGHT");
  const nextDirRef = useRef<Direction>("RIGHT");
  const foodsRef = useRef<Array<Point & { golden?: boolean }>>([]);
  const scoreRef = useRef(0);
  const manualRef = useRef(false);
  const lastManualInputRef = useRef(0);
  const crashFlashRef = useRef(0);

  // Track dark mode
  useEffect(() => {
    const sync = () =>
      setIsDark(document.documentElement.classList.contains("dark"));
    sync();
    const obs = new MutationObserver(sync);
    obs.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });
    return () => obs.disconnect();
  }, []);

  // Load high score
  useEffect(() => {
    try {
      const saved = Number(localStorage.getItem(BEST_SCORE_KEY) || "0");
      if (Number.isFinite(saved) && saved > 0) setBestScore(saved);
    } catch {
      // ignore
    }
  }, []);

  const persistBest = useCallback((candidate: number) => {
    setBestScore((prev) => {
      const next = Math.max(prev, candidate);
      try {
        localStorage.setItem(BEST_SCORE_KEY, String(next));
      } catch {
        // ignore
      }
      return next;
    });
  }, []);

  const ensureFoods = useCallback((cols: number, rows: number) => {
    const targetCount = 4;
    const occupied = [...snakeRef.current, ...foodsRef.current];
    while (foodsRef.current.length < targetCount) {
      const pos = spawnFood(cols, rows, occupied);
      const isGolden =
        foodsRef.current.every((f) => !f.golden) && Math.random() < 0.25;
      foodsRef.current.push({ ...pos, golden: isGolden });
      occupied.push(pos);
    }
  }, []);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const { width, height, cols, rows } = gridRef.current;
    ctx.clearRect(0, 0, width, height);

    // Very subtle ambient dot grid
    ctx.fillStyle = isDark
      ? "rgba(161, 161, 170, 0.10)"
      : "rgba(100, 116, 139, 0.13)";
    for (let x = 0; x < cols; x++) {
      for (let y = 0; y < rows; y++) {
        ctx.fillRect(
          x * CELL_SIZE + CELL_SIZE / 2 - 0.75,
          y * CELL_SIZE + CELL_SIZE / 2 - 0.75,
          1.5,
          1.5
        );
      }
    }

    // Draw food orbs
    for (const food of foodsRef.current) {
      const cx = food.x * CELL_SIZE + CELL_SIZE / 2;
      const cy = food.y * CELL_SIZE + CELL_SIZE / 2;
      ctx.save();
      if (food.golden) {
        ctx.fillStyle = isDark
          ? "rgba(251, 191, 36, 0.85)"
          : "rgba(217, 119, 6, 0.85)";
        ctx.shadowColor = "rgba(245, 158, 11, 0.7)";
        ctx.shadowBlur = 14;
        ctx.beginPath();
        ctx.arc(cx, cy, CELL_SIZE * 0.30, 0, Math.PI * 2);
        ctx.fill();
      } else {
        ctx.fillStyle = isDark
          ? "rgba(52, 211, 153, 0.80)"
          : "rgba(16, 185, 129, 0.82)";
        ctx.shadowColor = "rgba(16, 185, 129, 0.65)";
        ctx.shadowBlur = 12;
        ctx.beginPath();
        ctx.arc(cx, cy, CELL_SIZE * 0.27, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    // Draw snake segments
    const snake = snakeRef.current;
    const crashing = crashFlashRef.current > 0;
    snake.forEach((seg, idx) => {
      const x = seg.x * CELL_SIZE + 3;
      const y = seg.y * CELL_SIZE + 3;
      const s = CELL_SIZE - 6;

      if (crashing) {
        ctx.fillStyle = "rgba(239, 68, 68, 0.72)";
      } else if (idx === 0) {
        ctx.fillStyle = isDark
          ? "rgba(244, 244, 245, 0.86)"
          : "rgba(15, 23, 42, 0.82)";
      } else {
        const alpha = Math.max(0.24, 0.72 - idx * 0.022);
        ctx.fillStyle = isDark
          ? `rgba(16, 185, 129, ${alpha})`
          : `rgba(5, 150, 105, ${alpha})`;
      }

      ctx.beginPath();
      ctx.roundRect(x, y, s, s, idx === 0 ? 7 : 5);
      ctx.fill();

      // Head eyes so direction is immediately readable
      if (idx === 0) {
        ctx.fillStyle = isDark ? "#09090b" : "#ffffff";
        const d = dirRef.current;
        const r = 1.9;
        let e1: Point;
        let e2: Point;
        if (d === "RIGHT") {
          e1 = { x: x + s * 0.72, y: y + s * 0.28 };
          e2 = { x: x + s * 0.72, y: y + s * 0.72 };
        } else if (d === "LEFT") {
          e1 = { x: x + s * 0.28, y: y + s * 0.28 };
          e2 = { x: x + s * 0.28, y: y + s * 0.72 };
        } else if (d === "UP") {
          e1 = { x: x + s * 0.28, y: y + s * 0.28 };
          e2 = { x: x + s * 0.72, y: y + s * 0.28 };
        } else {
          e1 = { x: x + s * 0.28, y: y + s * 0.72 };
          e2 = { x: x + s * 0.72, y: y + s * 0.72 };
        }
        ctx.beginPath();
        ctx.arc(e1.x, e1.y, r, 0, Math.PI * 2);
        ctx.arc(e2.x, e2.y, r, 0, Math.PI * 2);
        ctx.fill();
      }
    });
  }, [isDark]);

  // Resize canvas to container
  useEffect(() => {
    const el = containerRef.current;
    const canvas = canvasRef.current;
    if (!el || !canvas) return;

    const updateSize = () => {
      const rect = el.getBoundingClientRect();
      const width = Math.max(320, Math.floor(rect.width));
      const height = Math.max(320, Math.floor(rect.height));
      const cols = Math.max(12, Math.floor(width / CELL_SIZE));
      const rows = Math.max(10, Math.floor(height / CELL_SIZE));

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      const ctx = canvas.getContext("2d");
      if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      gridRef.current = { cols, rows, width, height };
      // Wrap existing segments into new bounds
      snakeRef.current = snakeRef.current.map((p) => ({
        x: ((p.x % cols) + cols) % cols,
        y: ((p.y % rows) + rows) % rows,
      }));
      foodsRef.current = foodsRef.current.map((f) => ({
        ...f,
        x: ((f.x % cols) + cols) % cols,
        y: ((f.y % rows) + rows) % rows,
      }));
      ensureFoods(cols, rows);
      draw();
    };

    updateSize();
    const ro = new ResizeObserver(updateSize);
    ro.observe(el);
    return () => ro.disconnect();
  }, [draw, ensureFoods]);

  // Auto-pilot direction chooser when user isn't steering manually
  const chooseAutoDirection = useCallback((cols: number, rows: number): Direction => {
    const head = snakeRef.current[0];
    const current = dirRef.current;
    const target = foodsRef.current[0];

    const dirs: Direction[] = ["UP", "DOWN", "LEFT", "RIGHT"];
    const valid = dirs.filter((d) => OPPOSITE[current] !== d);
    const bodySet = new Set(
      snakeRef.current.slice(0, -1).map((p) => `${p.x},${p.y}`)
    );

    const stepPos = (d: Direction): Point => ({
      x: (head.x + (d === "RIGHT" ? 1 : d === "LEFT" ? -1 : 0) + cols) % cols,
      y: (head.y + (d === "DOWN" ? 1 : d === "UP" ? -1 : 0) + rows) % rows,
    });

    const safe = valid.filter((d) => {
      const p = stepPos(d);
      return !bodySet.has(`${p.x},${p.y}`);
    });
    const pool = safe.length > 0 ? safe : valid;

    if (!target) return pool.includes(current) ? current : pool[0];

    // Prefer continuing straight slightly unless a turn brings us closer (toroidal distance)
    let bestDir = pool[0];
    let bestDist = Infinity;
    for (const d of pool) {
      const p = stepPos(d);
      const dx = Math.min(Math.abs(p.x - target.x), cols - Math.abs(p.x - target.x));
      const dy = Math.min(Math.abs(p.y - target.y), rows - Math.abs(p.y - target.y));
      const dist = dx + dy - (d === current ? 0.15 : 0);
      if (dist < bestDist) {
        bestDist = dist;
        bestDir = d;
      }
    }
    return bestDir;
  }, []);

  // Main animation tick (always running with wrap-around edges!)
  useEffect(() => {
    const timer = window.setInterval(() => {
      const { cols, rows } = gridRef.current;
      ensureFoods(cols, rows);

      // Return gracefully to Auto mode after 30s of no manual steering
      if (
        manualRef.current &&
        lastManualInputRef.current > 0 &&
        Date.now() - lastManualInputRef.current >= MANUAL_IDLE_TIMEOUT_MS
      ) {
        manualRef.current = false;
        setManualMode(false);
        scoreRef.current = 0;
        setScore(0);
        if (snakeRef.current.length > INITIAL_LENGTH) {
          snakeRef.current = snakeRef.current.slice(0, INITIAL_LENGTH);
        }
      }

      if (crashFlashRef.current > 0) {
        crashFlashRef.current -= 1;
        draw();
        return;
      }

      if (!manualRef.current) {
        nextDirRef.current = chooseAutoDirection(cols, rows);
      }

      dirRef.current = nextDirRef.current;
      const head = snakeRef.current[0];
      const d = dirRef.current;

      // Toroidal wrap-around across all 4 screen edges
      const nextHead: Point = {
        x: (head.x + (d === "RIGHT" ? 1 : d === "LEFT" ? -1 : 0) + cols) % cols,
        y: (head.y + (d === "DOWN" ? 1 : d === "UP" ? -1 : 0) + rows) % rows,
      };

      const eatenIdx = foodsRef.current.findIndex(
        (f) => f.x === nextHead.x && f.y === nextHead.y
      );
      const bodyToCheck =
        eatenIdx >= 0 ? snakeRef.current : snakeRef.current.slice(0, -1);

      if (bodyToCheck.some((seg) => seg.x === nextHead.x && seg.y === nextHead.y)) {
        // Self-collision: brief flash, save best only in manual mode, reset length cleanly
        crashFlashRef.current = 4;
        if (manualRef.current) {
          persistBest(scoreRef.current);
        }
        scoreRef.current = 0;
        setScore(0);
        snakeRef.current = buildInitialSnake(cols, rows);
        dirRef.current = "RIGHT";
        nextDirRef.current = "RIGHT";
        draw();
        return;
      }

      let nextSnake = [nextHead, ...snakeRef.current];
      if (eatenIdx >= 0) {
        const eaten = foodsRef.current[eatenIdx];
        foodsRef.current.splice(eatenIdx, 1);

        if (manualRef.current) {
          // Only manual player steering counts toward Score and Best High Score
          const pts = eaten.golden ? 30 : 10;
          scoreRef.current += pts;
          setScore(scoreRef.current);
          persistBest(scoreRef.current);
        } else if (nextSnake.length > MAX_AUTO_LENGTH) {
          // In Auto mode, reset back to original size instead of growing indefinitely
          nextSnake = nextSnake.slice(0, INITIAL_LENGTH);
        }

        ensureFoods(cols, rows);
      } else {
        nextSnake.pop();
      }

      snakeRef.current = nextSnake;
      draw();
    }, TICK_MS);

    return () => window.clearInterval(timer);
  }, [chooseAutoDirection, draw, ensureFoods, persistBest]);

  // Keyboard listener: Arrow keys / WASD take control immediately
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable)
      ) {
        return;
      }

      const key = e.key.toLowerCase();
      let newDir: Direction | null = null;
      if (key === "arrowup" || key === "w") newDir = "UP";
      else if (key === "arrowdown" || key === "s") newDir = "DOWN";
      else if (key === "arrowleft" || key === "a") newDir = "LEFT";
      else if (key === "arrowright" || key === "d") newDir = "RIGHT";

      if (!newDir) return;
      e.preventDefault();
      lastManualInputRef.current = Date.now();
      if (!manualRef.current) {
        manualRef.current = true;
        setManualMode(true);
        scoreRef.current = 0;
        setScore(0);
      }
      if (OPPOSITE[dirRef.current] !== newDir) {
        nextDirRef.current = newDir;
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const handleToggleAuto = () => {
    const next = !manualRef.current;
    manualRef.current = next;
    setManualMode(next);
    if (next) {
      lastManualInputRef.current = Date.now();
    } else {
      scoreRef.current = 0;
      setScore(0);
      if (snakeRef.current.length > INITIAL_LENGTH) {
        snakeRef.current = snakeRef.current.slice(0, INITIAL_LENGTH);
      }
    }
  };

  const handleReset = () => {
    const { cols, rows } = gridRef.current;
    snakeRef.current = buildInitialSnake(cols, rows);
    dirRef.current = "RIGHT";
    nextDirRef.current = "RIGHT";
    foodsRef.current = [];
    scoreRef.current = 0;
    setScore(0);
    ensureFoods(cols, rows);
    draw();
  };

  return (
    <div
      ref={containerRef}
      className="pointer-events-none absolute inset-0 z-0 overflow-hidden"
      aria-hidden="true"
    >
      <canvas ref={canvasRef} className="block h-full w-full" />

      {/* Subtle bottom-right interactive HUD pill */}
      <div className="pointer-events-auto absolute bottom-3 right-3 flex items-center gap-2 rounded-full border border-slate-200/80 bg-white/85 px-3 py-1.5 text-[11px] text-slate-600 shadow-sm backdrop-blur-md dark:border-zinc-800/90 dark:bg-zinc-900/80 dark:text-zinc-300">
        <span className="inline-flex items-center gap-1.5 font-medium">
          <span className="h-2 w-2 rounded-full bg-emerald-500" />
          <span>{manualMode ? "Manual" : "Auto"}</span>
        </span>
        <span className="text-slate-300 dark:text-zinc-700">·</span>
        <span>
          Score <strong className="font-mono text-emerald-600 dark:text-emerald-400">{score}</strong>
        </span>
        <span className="inline-flex items-center gap-1">
          <Trophy className="h-3 w-3 text-amber-500" />
          <strong className="font-mono">{bestScore}</strong>
        </span>
        <span className="hidden text-slate-400 dark:text-zinc-500 sm:inline">
          · Arrows / WASD to steer
        </span>
        <button
          type="button"
          onClick={handleToggleAuto}
          className="rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-700 hover:bg-slate-100 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-700"
        >
          {manualMode ? "Auto" : "Steer"}
        </button>
        <button
          type="button"
          onClick={handleReset}
          title="Reset Snake"
          className="rounded-md p-0.5 text-slate-500 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-white"
        >
          <RotateCcw className="h-3 w-3" />
        </button>
      </div>
    </div>
  );
}
