export default function Chat() {
  return (
    <div className="p-6" data-testid="page-chat">
      <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">AI Chat</h1>
      <p className="mt-2 text-sm text-[var(--color-text-secondary)]">
        Full-screen AI Chat with SSE streaming. All platform commands routed through conversation.
      </p>
    </div>
  );
}
