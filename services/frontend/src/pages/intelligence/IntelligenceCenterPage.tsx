import LeaderboardTable from "./components/LeaderboardTable";
import AllocationChart from "./components/AllocationChart";
import MlComparisonTable from "./components/MlComparisonTable";
import AutoPilotLog from "./components/AutoPilotLog";

export default function IntelligenceCenterPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Intelligence Center</h1>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <LeaderboardTable />
        </div>
        <div>
          <AllocationChart />
        </div>
      </div>

      <MlComparisonTable />
      <AutoPilotLog />
    </div>
  );
}
