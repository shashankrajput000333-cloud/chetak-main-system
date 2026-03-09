export default function PlaceholderPage({ params }: { params?: Record<string, unknown> }) {
  return (
    <div className="flex items-center justify-center h-full">
      <div className="text-center">
        <h2 className="text-lg font-semibold text-[var(--color-text-primary)] mb-2">Coming Soon</h2>
        <p className="text-sm text-[var(--color-text-secondary)]">
          This page is under development.
          {params && Object.keys(params).length > 0 && (
            <span className="block mt-1 text-xs font-mono text-[var(--color-text-muted)]">
              Params: {JSON.stringify(params)}
            </span>
          )}
        </p>
      </div>
    </div>
  );
}
