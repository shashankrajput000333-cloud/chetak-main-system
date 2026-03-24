import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Shield, ShieldAlert, ShieldOff } from "lucide-react";
import { riskApi } from "@/api/endpoints/risk";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { formatISTTime, formatISTDate } from "@/lib/formatters";

type PinAction = "activate" | "reset";

export function KillSwitchPanel() {
  const queryClient = useQueryClient();
  const [pinDialogOpen, setPinDialogOpen] = useState(false);
  const [pinAction, setPinAction] = useState<PinAction>("activate");
  const [pin, setPin] = useState("");
  const [reason, setReason] = useState("");

  const { data: status, isLoading } = useQuery({
    queryKey: ["kill-switch"],
    queryFn: () => riskApi.getKillSwitch().then((r) => r.data),
  });

  const activateMutation = useMutation({
    mutationFn: ({ reason, pin }: { reason: string; pin: string }) =>
      riskApi.activateKillSwitch(reason, pin),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["kill-switch"] });
      toast.success("Kill switch activated");
      closePinDialog();
    },
    onError: () => {
      toast.error("Failed to activate kill switch");
    },
  });

  const resetMutation = useMutation({
    mutationFn: (pin: string) => riskApi.resetKillSwitch(pin),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["kill-switch"] });
      toast.success("Kill switch reset");
      closePinDialog();
    },
    onError: () => {
      toast.error("Failed to reset kill switch");
    },
  });

  function openPinDialog(action: PinAction) {
    setPinAction(action);
    setPin("");
    setReason("");
    setPinDialogOpen(true);
  }

  function closePinDialog() {
    setPinDialogOpen(false);
    setPin("");
    setReason("");
  }

  function handleConfirm() {
    if (pin.length !== 4) {
      toast.error("PIN must be 4 digits");
      return;
    }
    if (pinAction === "activate") {
      if (!reason.trim()) {
        toast.error("Reason is required");
        return;
      }
      activateMutation.mutate({ reason: reason.trim(), pin });
    } else {
      resetMutation.mutate(pin);
    }
  }

  const isPending = activateMutation.isPending || resetMutation.isPending;

  if (isLoading) {
    return (
      <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
        <CardHeader className="py-3">
          <CardTitle className="text-sm font-medium">Kill Switch</CardTitle>
        </CardHeader>
        <CardContent>
          <LoadingSkeleton rows={4} />
        </CardContent>
      </Card>
    );
  }

  const isActive = status?.is_active ?? false;
  const history = status?.history?.slice(0, 5) ?? [];

  return (
    <>
      <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
        <CardHeader className="py-3">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <Shield className="size-4" />
            Kill Switch
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Status indicator */}
          <div className="flex items-center gap-3">
            <div className="relative">
              <div
                className={`w-4 h-4 rounded-full ${
                  isActive ? "bg-[var(--color-loss)]" : "bg-[var(--color-profit)]"
                }`}
              />
              {isActive && (
                <div className="absolute inset-0 w-4 h-4 rounded-full bg-[var(--color-loss)] animate-ping opacity-75" />
              )}
            </div>
            <span className="text-2xl font-bold text-[var(--color-text-primary)]">
              {isActive ? "ACTIVE" : "SAFE"}
            </span>
          </div>

          {/* Reason when active */}
          {isActive && status?.reason && (
            <div className="text-sm text-[var(--color-loss)] bg-[var(--color-loss)]/10 rounded-md px-3 py-2">
              <span className="font-medium">Reason:</span> {status.reason}
            </div>
          )}

          {/* Action buttons */}
          <div className="flex gap-2">
            {!isActive && (
              <Button
                variant="destructive"
                size="sm"
                onClick={() => openPinDialog("activate")}
              >
                <ShieldAlert className="size-4" />
                Activate Kill Switch
              </Button>
            )}
            {isActive && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => openPinDialog("reset")}
              >
                <ShieldOff className="size-4" />
                Reset Kill Switch
              </Button>
            )}
          </div>

          {/* History */}
          {history.length > 0 && (
            <div className="space-y-1">
              <h4 className="text-xs font-medium text-[var(--color-text-secondary)] uppercase tracking-wider">
                Recent Events
              </h4>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--color-border)]">
                      <th className="text-left py-1.5 text-[var(--color-text-muted)] font-medium">Time</th>
                      <th className="text-left py-1.5 text-[var(--color-text-muted)] font-medium">By</th>
                      <th className="text-left py-1.5 text-[var(--color-text-muted)] font-medium">Reason</th>
                      <th className="text-right py-1.5 text-[var(--color-text-muted)] font-medium">Cancelled</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.map((event, i) => (
                      <tr key={i} className="border-b border-[var(--color-border)]/50">
                        <td className="py-1.5 text-[var(--color-text-secondary)] whitespace-nowrap">
                          {formatISTDate(event.timestamp_ms)} {formatISTTime(event.timestamp_ms)}
                        </td>
                        <td className="py-1.5 text-[var(--color-text-secondary)]">
                          {event.triggered_by}
                        </td>
                        <td className="py-1.5 text-[var(--color-text-secondary)] max-w-[200px] truncate">
                          {event.reason}
                        </td>
                        <td className="py-1.5 text-right text-[var(--color-text-secondary)]">
                          <Badge variant="secondary" className="text-[10px]">
                            {event.cancelled_orders}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* PIN Dialog */}
      <Dialog open={pinDialogOpen} onOpenChange={setPinDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>
              {pinAction === "activate" ? "Activate Kill Switch" : "Reset Kill Switch"}
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            {pinAction === "activate" && (
              <div className="space-y-2">
                <label className="text-sm text-[var(--color-text-secondary)]">Reason</label>
                <Input
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Enter reason for activation..."
                />
              </div>
            )}
            <div className="space-y-2">
              <label className="text-sm text-[var(--color-text-secondary)]">PIN</label>
              <Input
                type="password"
                maxLength={4}
                value={pin}
                onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
                placeholder="4-digit PIN"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={closePinDialog}>
              Cancel
            </Button>
            <Button
              variant={pinAction === "activate" ? "destructive" : "default"}
              onClick={handleConfirm}
              disabled={isPending || pin.length !== 4}
            >
              {isPending ? "Processing..." : "Confirm"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
