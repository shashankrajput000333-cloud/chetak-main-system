import { useState } from "react";
import { FlaskConical } from "lucide-react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { BacktestTab } from "./components/backtest-tab";
import { PaperTradingTab } from "./components/paper-trading-tab";
import { ScannerTab } from "./components/scanner-tab";
import { PortfolioTab } from "./components/portfolio-tab";
import { StressTab } from "./components/stress-tab";
import { MLBacktestTab } from "./components/ml-backtest-tab";

const TABS = [
  { value: "backtest", label: "Backtest" },
  { value: "paper", label: "Paper Trading" },
  { value: "scanner", label: "Scanner" },
  { value: "portfolio", label: "Portfolio" },
  { value: "stress", label: "Stress" },
  { value: "ml", label: "ML" },
] as const;

export default function SimulationPage() {
  const [activeTab, setActiveTab] = useState("backtest");

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center gap-2">
        <FlaskConical size={20} className="text-[var(--color-primary)]" />
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
          Simulation
        </h1>
      </div>

      {/* Tabs */}
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          {TABS.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>

        <TabsContent value="backtest">
          <BacktestTab />
        </TabsContent>
        <TabsContent value="paper">
          <PaperTradingTab />
        </TabsContent>
        <TabsContent value="scanner">
          <ScannerTab />
        </TabsContent>
        <TabsContent value="portfolio">
          <PortfolioTab />
        </TabsContent>
        <TabsContent value="stress">
          <StressTab />
        </TabsContent>
        <TabsContent value="ml">
          <MLBacktestTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}
