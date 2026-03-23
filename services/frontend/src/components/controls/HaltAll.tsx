import { useState } from "react";
import { PauseCircle } from "lucide-react";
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
 * Halt All — pauses all strategies without activating the kill switch.
 * Strategies can be individually resumed after halt.
 */
export function HaltAll() {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);

  async function handleHalt() {
    setLoading(true);
    try {
      await api.post("/strategies/halt-all");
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
              data-testid="halt-all-btn"
              className="w-10 h-10 text-[var(--color-warn)] hover:bg-[var(--color-warn-bg)] hover:text-[var(--color-warn)]"
            >
              <PauseCircle className="w-5 h-5" />
            </Button>
          </DialogTrigger>
        </TooltipTrigger>
        <TooltipContent side="right" sideOffset={8}>
          Halt All Strategies
        </TooltipContent>
      </Tooltip>
      <DialogContent className="sm:max-w-md bg-[var(--color-surface-1)]">
        <DialogHeader>
          <DialogTitle className="text-[var(--color-warn)]">
            Halt All Strategies
          </DialogTitle>
          <DialogDescription>
            This will pause all active strategies. No new signals will be generated,
            but existing orders will be allowed to complete. Strategies can be
            individually resumed later.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={() => setOpen(false)} disabled={loading}>
            Cancel
          </Button>
          <Button
            className="bg-[var(--color-warn)] text-[var(--color-text-inverse)] hover:bg-[var(--color-warn)]/90"
            onClick={handleHalt}
            disabled={loading}
            data-testid="halt-all-confirm"
          >
            {loading ? "Halting..." : "PAUSE ALL STRATEGIES"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
