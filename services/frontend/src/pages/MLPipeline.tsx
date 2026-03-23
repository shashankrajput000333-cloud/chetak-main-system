export default function MLPipeline() {
  return (
    <div className="p-6" data-testid="page-ml">
      <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">ML Pipeline</h1>
      <p className="mt-2 text-sm text-[var(--color-text-secondary)]">
        Model comparison, drift heatmap, anomaly scatter, feature importance, 3D loss surface.
      </p>
    </div>
  );
}
