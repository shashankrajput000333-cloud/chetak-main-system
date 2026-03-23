export default function Pipeline() {
  return (
    <div className="p-6" data-testid="page-pipeline">
      <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">Pipeline Observatory</h1>
      <p className="mt-2 text-sm text-[var(--color-text-secondary)]">
        React Flow DAG — data pipeline, task execution status, Celery task feed.
      </p>
    </div>
  );
}
