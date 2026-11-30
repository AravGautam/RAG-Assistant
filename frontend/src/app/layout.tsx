import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PDF Assistant",
  description:
    "Your private document workspace for instant answers and page references.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased selection:bg-zinc-900 selection:text-white dark:bg-zinc-950 dark:text-zinc-100 dark:selection:bg-zinc-200 dark:selection:text-zinc-950">
        {children}
      </body>
    </html>
  );
}
