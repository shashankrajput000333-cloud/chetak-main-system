import { Suspense } from "react";
import { Outlet } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import { StatusBar } from "./StatusBar";
import { ChatPanel } from "./ChatPanel";
import { ErrorBoundary } from "@/components/feedback/error-boundary";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { Toaster } from "@/components/ui/sonner";

/**
 * AppShell — Global layout container.
 *
 * Structure:
 * ┌──────────┬──────────────────────────────────┬──────────┐
 * │ Sidebar  │  TopBar                           │          │
 * │ (56px)   ├──────────────────────────────────┤  Chat    │
 * │          │  Main Content (Outlet)            │  Panel   │
 * │          │                                    │  (20%)   │
 * │          ├──────────────────────────────────┤          │
 * │          │  StatusBar (28px)                 │          │
 * └──────────┴──────────────────────────────────┴──────────┘
 */
export function AppShell() {
  return (
    <div className="flex h-screen bg-[var(--color-background)] overflow-hidden" data-testid="app-shell">
      {/* Left: Sidebar */}
      <Sidebar />

      {/* Center: TopBar + Content + StatusBar */}
      <div className="flex-1 flex flex-col min-w-0">
        <TopBar />
        <main className="flex-1 overflow-auto" data-testid="main-content">
          <ErrorBoundary>
            <Suspense fallback={<LoadingSkeleton rows={8} />}>
              <Outlet />
            </Suspense>
          </ErrorBoundary>
        </main>
        <StatusBar />
      </div>

      {/* Right: Chat Panel (collapsible) */}
      <ChatPanel />

      {/* Toast notifications */}
      <Toaster position="bottom-right" richColors />
    </div>
  );
}
