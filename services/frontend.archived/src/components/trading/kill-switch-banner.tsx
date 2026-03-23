import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, X } from "lucide-react";
import { Button } from "@/components/ui/button";

interface KillSwitchBannerProps {
  isActive: boolean;
}

export function KillSwitchBanner({ isActive }: KillSwitchBannerProps) {
  const [dismissed, setDismissed] = useState(false);

  // Reset dismissed state when kill switch is toggled off then on
  if (!isActive && dismissed) {
    setDismissed(false);
  }

  const show = isActive && !dismissed;

  return (
    <AnimatePresence>
      {show && (
        <motion.div
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="overflow-hidden"
        >
          <div className="flex items-center justify-between bg-destructive px-4 py-2 text-sm font-semibold text-white">
            <div className="flex items-center gap-2">
              <AlertTriangle className="size-4" />
              <span>KILL SWITCH ACTIVE — All trading halted</span>
            </div>
            <Button
              variant="ghost"
              size="icon-xs"
              className="text-white hover:bg-white/20 hover:text-white"
              onClick={() => setDismissed(true)}
              aria-label="Dismiss banner"
            >
              <X className="size-3.5" />
            </Button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
