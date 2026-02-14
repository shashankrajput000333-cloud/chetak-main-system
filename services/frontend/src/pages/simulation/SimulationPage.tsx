import { useState } from "react";
import { clsx } from "clsx";
import BacktestTab from "./components/BacktestTab";
import PaperTradingTab from "./components/PaperTradingTab";
import ScannerTab from "./components/ScannerTab";

type TabId = "backtest" | "paper" | "scanner";

const TABS: { id: TabId; label: string }[] = [
  { id: "backtest", label: "Backtest" },
  { id: "paper", label: "Paper Trading" },
  { id: "scanner", label: "Scanner" },
];

export default function SimulationPage() {
  const [activeTab, setActiveTab] = useState<TabId>("backtest");

  return (
    <div className="min-h-screen bg-surface-900">
      <header className="border-b border-slate-700/50 px-6 py-4">
        <h1 className="text-xl font-semibold text-slate-100">Simulation</h1>
      </header>

      <main className="p-6">
        <div className="mb-6 flex border-b border-slate-700/50">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={clsx(
                "px-4 py-3 text-sm font-medium transition-colors",
                activeTab === tab.id
                  ? "border-b-2 border-indigo-500 text-indigo-400"
                  : "text-slate-400 hover:text-slate-200"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {activeTab === "backtest" && <BacktestTab />}
        {activeTab === "paper" && <PaperTradingTab />}
        {activeTab === "scanner" && <ScannerTab />}
      </main>
    </div>
  );
}
