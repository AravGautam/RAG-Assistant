"use client";

import { useEffect, useState } from "react";
import { flushSync } from "react-dom";

export const THEME_STORAGE_KEY = "rag_ui_theme";

type DocumentWithTransition = Document & {
  startViewTransition?: (cb: () => void) => {
    finished: Promise<void>;
  };
};

function spawnWaveRing(
  cx: number,
  cy: number,
  radius: number,
  direction: "out" | "in"
) {
  const ring = document.createElement("div");
  ring.className =
    direction === "out" ? "theme-wave-ring-out" : "theme-wave-ring-in";
  const size = radius * 2;
  ring.style.left = `${cx}px`;
  ring.style.top = `${cy}px`;
  ring.style.width = `${size}px`;
  ring.style.height = `${size}px`;
  document.body.appendChild(ring);
  window.setTimeout(() => {
    ring.remove();
  }, 1250);
}

export function useAnimatedTheme() {
  const [darkMode, setDarkMode] = useState(false);

  useEffect(() => {
    const savedTheme = localStorage.getItem(THEME_STORAGE_KEY);
    const isDark = savedTheme === "dark";
    setDarkMode(isDark);
    document.documentElement.classList.toggle("dark", isDark);
  }, []);

  const toggleTheme = (originEvent?: React.MouseEvent<HTMLElement>) => {
    const nextDark = !darkMode;
    const root = document.documentElement;

    // Compute exact click origin (button center) for circular wave / convergence
    let cx = window.innerWidth - 48;
    let cy = 28;
    if (originEvent?.currentTarget) {
      const rect = originEvent.currentTarget.getBoundingClientRect();
      cx = rect.left + rect.width / 2;
      cy = rect.top + rect.height / 2;
    } else if (originEvent) {
      cx = originEvent.clientX;
      cy = originEvent.clientY;
    }

    const maxX = Math.max(cx, window.innerWidth - cx);
    const maxY = Math.max(cy, window.innerHeight - cy);
    const maxRadius = Math.hypot(maxX, maxY);

    root.style.setProperty("--tx", `${cx}px`);
    root.style.setProperty("--ty", `${cy}px`);
    root.style.setProperty("--tr", `${maxRadius}px`);
    root.setAttribute("data-theme-transition", nextDark ? "to-dark" : "to-light");

    const applyTheme = () => {
      flushSync(() => {
        setDarkMode(nextDark);
      });
      localStorage.setItem(THEME_STORAGE_KEY, nextDark ? "dark" : "light");
      root.classList.toggle("dark", nextDark);
    };

    const doc = document as DocumentWithTransition;
    if (!doc.startViewTransition) {
      applyTheme();
      root.removeAttribute("data-theme-transition");
      return;
    }

    spawnWaveRing(cx, cy, maxRadius, nextDark ? "in" : "out");

    const transition = doc.startViewTransition(() => {
      applyTheme();
    });

    transition.finished.finally(() => {
      root.removeAttribute("data-theme-transition");
    });
  };

  return { darkMode, toggleTheme };
}
