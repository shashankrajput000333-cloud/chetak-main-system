import { useConnectionStore } from "@/stores/connectionStore";

export function ConnectionStatus() {
  const status = useConnectionStore((state) => state.status);

  return (
    <div className="flex items-center gap-2 text-sm">
      {status === "connected" && (
        <>
          <div className="w-2 h-2 rounded-full bg-[#10b981]" />
          <span className="text-[#10b981] font-medium">Live</span>
        </>
      )}

      {status === "reconnecting" && (
        <>
          <div className="w-2 h-2 rounded-full bg-[#f59e0b] animate-pulse" />
          <span className="text-[#f59e0b] font-medium">Reconnecting...</span>
        </>
      )}

      {status === "disconnected" && (
        <>
          <div className="w-2 h-2 rounded-full bg-[#ef4444]" />
          <span className="text-[#ef4444] font-medium">Offline</span>
        </>
      )}
    </div>
  );
}
