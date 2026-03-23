export default function SettingsPage() {
  return (
    <div className="p-6" data-testid="page-settings">
      <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">Settings</h1>
      <p className="mt-2 text-sm text-[var(--color-text-secondary)]">
        Platform configuration — density toggle, theme, notification preferences, API keys.
      </p>
    </div>
  );
}
