import { Suspense, lazy } from "react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { ErrorBoundary } from "@/components/feedback/error-boundary";
import { PageHeader } from "@/components/feedback/PageHeader";
import { useSimulationStore } from "@/components/widgets/simulation/useSimulationStore";
import { cn } from "@/lib/utils";
import { FlaskConical } from "lucide-react";

// Lazy-load each widget for code splitting
const BacktestConfig = lazy(() =>
  import("@/components/widgets/simulation/BacktestConfig").then((m) => ({
    default: m.BacktestConfig,
  })),
);
const EquityMonteCarlo = lazy(() =>
  import("@/components/widgets/simulation/EquityMonteCarlo").then((m) => ({
    default: m.EquityMonteCarlo,
  })),
);
const MultiTFMatrix = lazy(() =>
  import("@/components/widgets/simulation/MultiTFMatrix").then((m) => ({
    default: m.MultiTFMatrix,
  })),
);
const RegimeTearsheet = lazy(() =>
  import("@/components/widgets/simulation/RegimeTearsheet").then((m) => ({
    default: m.RegimeTearsheet,
  })),
);
const TradeScatterSim = lazy(() =>
  import("@/components/widgets/simulation/TradeScatterSim").then((m) => ({
    default: m.TradeScatterSim,
  })),
);
const CostWaterfall = lazy(() =>
  import("@/components/widgets/simulation/CostWaterfall").then((m) => ({
    default: m.CostWaterfall,
  })),
);
const WalkForwardTable = lazy(() =>
  import("@/components/widgets/simulation/WalkForwardTable").then((m) => ({
    default: m.WalkForwardTable,
  })),
);
const UniverseHeatmap = lazy(() =>
  import("@/components/widgets/simulation/UniverseHeatmap").then((m) => ({
    default: m.UniverseHeatmap,
  })),
);
const TopPerformers = lazy(() =>
  import("@/components/widgets/simulation/TopPerformers").then((m) => ({
    default: m.TopPerformers,
  })),
);
const DSRRanking = lazy(() =>
  import("@/components/widgets/simulation/DSRRanking").then((m) => ({
    default: m.DSRRanking,
  })),
);
const DrawdownSim = lazy(() =>
  import("@/components/widgets/simulation/DrawdownSim").then((m) => ({
    default: m.DrawdownSim,
  })),
);
const MonthlyCalendar = lazy(() =>
  import("@/components/widgets/simulation/MonthlyCalendar").then((m) => ({
    default: m.MonthlyCalendar,
  })),
);

function WidgetSkeleton() {
  return (
    <div className="p-4 space-y-3" data-testid="sim-widget-skeleton">
      <Skeleton className="h-4 w-32 bg-[var(--color-surface-2)]" />
      <Skeleton className="h-48 w-full bg-[var(--color-surface-2)]" />
    </div>
  );
}

function WidgetCard({
  title,
  children,
  heightClass = "h-[320px]",
  testId,
}: {
  title: string;
  children: React.ReactNode;
  heightClass?: string;
  testId?: string;
}) {
  return (
    <div
      className={cn(
        "bg-[var(--color-surface-1)] border border-[var(--color-surface-3)] rounded-lg overflow-hidden",
        heightClass,
      )}
      data-testid={testId}
    >
      <div className="py-2 px-4 border-b border-[var(--color-surface-3)]">
        <h3 className="text-xs font-medium text-[var(--color-text-secondary)] uppercase tracking-wider">
          {title}
        </h3>
      </div>
      <div className="h-[calc(100%-33px)] overflow-auto">
        <ErrorBoundary>
          <Suspense fallback={<WidgetSkeleton />}>{children}</Suspense>
        </ErrorBoundary>
      </div>
    </div>
  );
}

/**
 * SimulationLab -- Advanced backtesting and simulation screen.
 *
 * Layout:
 * - Config panel at top (always visible)
 * - Tabs: "Single Backtest" | "Universe Scan" | "Walk-Forward" | "Statistics"
 *
 * Single Backtest:  Equity MC, Trade Scatter, Cost Waterfall, Multi-TF Matrix, Drawdown, Monthly Calendar
 * Universe Scan:    Universe Heatmap, Top Performers, DSR Ranking
 * Walk-Forward:     Walk-Forward Table
 * Statistics:       DSR Ranking + Regime Tearsheet
 */
export default function SimulationLab() {
  const activeTab = useSimulationStore((s) => s.activeTab);
  const setActiveTab = useSimulationStore((s) => s.setActiveTab);

  return (
    <div className="p-2 space-y-3" data-testid="page-simulation">
      <PageHeader
        icon={<FlaskConical className="w-4.5 h-4.5 text-[var(--color-primary)]" />}
        title="Simulation Lab"
        subtitle="Advanced backtesting · Monte Carlo · Walk-forward validation"
        rightLabel="12 Simulation Widgets"
      />

      {/* Config panel — always visible */}
      <ErrorBoundary>
        <Suspense fallback={<WidgetSkeleton />}>
          <BacktestConfig />
        </Suspense>
      </ErrorBoundary>

      {/* Tabbed content */}
      <Tabs
        value={activeTab}
        onValueChange={(v) =>
          setActiveTab(v as "single" | "universe" | "walkforward" | "statistics")
        }
        data-testid="sim-tabs"
      >
        <TabsList
          className={cn(
            "bg-[var(--color-surface-1)] border border-[var(--color-surface-3)]",
          )}
        >
          <TabsTrigger value="single" data-testid="tab-single">
            Single Backtest
          </TabsTrigger>
          <TabsTrigger value="universe" data-testid="tab-universe">
            Universe Scan
          </TabsTrigger>
          <TabsTrigger value="walkforward" data-testid="tab-walkforward">
            Walk-Forward
          </TabsTrigger>
          <TabsTrigger value="statistics" data-testid="tab-statistics">
            Statistics
          </TabsTrigger>
        </TabsList>

        {/* Single Backtest Tab */}
        <TabsContent value="single" className="mt-3">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <WidgetCard
              title="Equity Curve + MC Bands"
              heightClass="h-[360px]"
              testId="card-equity-mc"
            >
              <EquityMonteCarlo />
            </WidgetCard>

            <WidgetCard
              title="Multi-Timeframe Matrix"
              heightClass="h-[360px]"
              testId="card-multi-tf"
            >
              <MultiTFMatrix />
            </WidgetCard>

            <WidgetCard
              title="Trade Scatter"
              heightClass="h-[320px]"
              testId="card-trade-scatter"
            >
              <TradeScatterSim />
            </WidgetCard>

            <WidgetCard
              title="Cost Waterfall"
              heightClass="h-[320px]"
              testId="card-cost-waterfall"
            >
              <CostWaterfall />
            </WidgetCard>

            <WidgetCard
              title="Drawdown Analysis"
              heightClass="h-[300px]"
              testId="card-drawdown-sim"
            >
              <DrawdownSim />
            </WidgetCard>

            <WidgetCard
              title="Monthly Returns"
              heightClass="h-[300px]"
              testId="card-monthly-calendar"
            >
              <MonthlyCalendar />
            </WidgetCard>
          </div>
        </TabsContent>

        {/* Universe Scan Tab */}
        <TabsContent value="universe" className="mt-3">
          <div className="space-y-3">
            <WidgetCard
              title="Universe Scan Heatmap"
              heightClass="h-[480px]"
              testId="card-universe-heatmap"
            >
              <UniverseHeatmap />
            </WidgetCard>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              <WidgetCard
                title="Top Performers"
                heightClass="h-[360px]"
                testId="card-top-performers"
              >
                <TopPerformers />
              </WidgetCard>

              <WidgetCard
                title="Deflated Sharpe Ranking"
                heightClass="h-[360px]"
                testId="card-dsr-ranking"
              >
                <DSRRanking />
              </WidgetCard>
            </div>
          </div>
        </TabsContent>

        {/* Walk-Forward Tab */}
        <TabsContent value="walkforward" className="mt-3">
          <WidgetCard
            title="Walk-Forward Validation"
            heightClass="h-[480px]"
            testId="card-walk-forward"
          >
            <WalkForwardTable />
          </WidgetCard>
        </TabsContent>

        {/* Statistics Tab */}
        <TabsContent value="statistics" className="mt-3">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <WidgetCard
              title="Deflated Sharpe Ranking"
              heightClass="h-[400px]"
              testId="card-stats-dsr"
            >
              <DSRRanking />
            </WidgetCard>

            <WidgetCard
              title="Regime-Conditional Tearsheet"
              heightClass="h-[400px]"
              testId="card-regime-tearsheet"
            >
              <RegimeTearsheet />
            </WidgetCard>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
