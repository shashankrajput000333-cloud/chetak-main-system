import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import BacktestTab from "./components/BacktestTab";
import PaperTradingTab from "./components/PaperTradingTab";
import ScannerTab from "./components/ScannerTab";
import PortfolioTab from "./components/PortfolioTab";
import StressTab from "./components/StressTab";
import MlBacktestTab from "./components/MlBacktestTab";

export default function SimulationPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Simulation</h1>

      <Tabs defaultValue="backtest">
        <TabsList>
          <TabsTrigger value="backtest">Backtest</TabsTrigger>
          <TabsTrigger value="portfolio">Portfolio</TabsTrigger>
          <TabsTrigger value="stress">Stress Test</TabsTrigger>
          <TabsTrigger value="ml">ML Backtest</TabsTrigger>
          <TabsTrigger value="paper">Paper Trading</TabsTrigger>
          <TabsTrigger value="scanner">Scanner</TabsTrigger>
        </TabsList>
        <TabsContent value="backtest" className="mt-6">
          <BacktestTab />
        </TabsContent>
        <TabsContent value="portfolio" className="mt-6">
          <PortfolioTab />
        </TabsContent>
        <TabsContent value="stress" className="mt-6">
          <StressTab />
        </TabsContent>
        <TabsContent value="ml" className="mt-6">
          <MlBacktestTab />
        </TabsContent>
        <TabsContent value="paper" className="mt-6">
          <PaperTradingTab />
        </TabsContent>
        <TabsContent value="scanner" className="mt-6">
          <ScannerTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}
