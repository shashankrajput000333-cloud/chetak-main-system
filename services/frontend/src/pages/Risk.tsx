export default function Risk() {
  return (
    <div className="p-6" data-testid="page-risk">
      <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">Risk Dashboard</h1>
      <p className="mt-2 text-sm text-[var(--color-text-secondary)]">
        VaR gauge, correlation heatmap, exposure treemap, OTR monitor, kill switch panel.
      </p>
    </div>
  );
}
