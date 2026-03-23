export default function Dashboard() {
  return (
    <div className="p-6" data-testid="page-dashboard">
      <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">Dashboard</h1>
      <p className="mt-2 text-sm text-[var(--color-text-secondary)]">
        Autonomous trading overview — KPI cards, equity curve, positions, orders, strategy health.
      </p>
    </div>
  );
}
