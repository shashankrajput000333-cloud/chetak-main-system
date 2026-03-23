import { useState } from "react";
import { OctagonX } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import api from "@/api/client";

/**
 * Kill Switch — emergency halt of ALL trading activity.
 * T3 safety tier action. Requires confirmation dialog.
 */
export function KillSwitch() {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);

  async function handleActivate() {
    setLoading(true);
    try {
      await api.post("/trading/kill-switch", { action: "activate" });
    } catch {
      // Error handled by API interceptor / toast
    } finally {
      setLoading(false);
      setOpen(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Tooltip>
        <TooltipTrigger asChild>
          <DialogTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              data-testid="kill-switch-btn"
              className="w-10 h-10 text-[var(--color-error)] hover:bg-[var(--color-loss-bg)] hover:text-[var(--color-error)]"
            >
              <OctagonX className="w-5 h-5" />
            </Button>
          </DialogTrigger>
        </TooltipTrigger>
        <TooltipContent side="right" sideOffset={8}>
          Kill Switch
        </TooltipContent>
      </Tooltip>
      <DialogContent className="sm:max-w-md bg-[var(--color-surface-1)]">
        <DialogHeader>
          <DialogTitle className="text-[var(--color-error)]">
            Activate Kill Switch
          </DialogTitle>
          <DialogDescription>
            This will immediately halt ALL trading activity, cancel all pending orders,
            and prevent any new orders from being placed. This action requires manual
            reset to resume trading.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={() => setOpen(false)} disabled={loading}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            onClick={handleActivate}
            disabled={loading}
            data-testid="kill-switch-confirm"
          >
            {loading ? "Activating..." : "KILL ALL TRADING"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
