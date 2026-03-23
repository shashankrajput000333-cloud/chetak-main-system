import { useState, useCallback, useRef, useEffect } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ShieldAlert } from "lucide-react";
import type { ConfirmationRequest } from "@/stores/chat.store";

interface PINDialogProps {
  confirmation: ConfirmationRequest | null;
  onConfirm: (pin?: string) => void;
  onReject: () => void;
  error?: string | null;
}

export function PINDialog({
  confirmation,
  onConfirm,
  onReject,
  error,
}: PINDialogProps) {
  const [pin, setPin] = useState("");
  const [localError, setLocalError] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const needsPin = confirmation?.tier === "T2" || confirmation?.tier === "T3";
  const isOpen = confirmation !== null;

  // Auto-focus the PIN input when dialog opens
  useEffect(() => {
    if (isOpen && needsPin) {
      // Small delay to let dialog render
      const timer = setTimeout(() => {
        inputRef.current?.focus();
      }, 100);
      return () => clearTimeout(timer);
    }
  }, [isOpen, needsPin]);

  // Reset state when dialog opens/closes
  useEffect(() => {
    if (!isOpen) {
      setPin("");
      setLocalError("");
    }
  }, [isOpen]);

  const handleConfirm = useCallback(() => {
    if (needsPin) {
      if (pin.length !== 4) {
        setLocalError("PIN must be 4 digits");
        return;
      }
      if (!/^\d{4}$/.test(pin)) {
        setLocalError("PIN must be numeric");
        return;
      }
      setLocalError("");
      onConfirm(pin);
    } else {
      onConfirm();
    }
  }, [needsPin, pin, onConfirm]);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === "Enter") {
        e.preventDefault();
        handleConfirm();
      }
    },
    [handleConfirm],
  );

  const handlePinChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const value = e.target.value.replace(/\D/g, "").slice(0, 4);
      setPin(value);
      setLocalError("");
    },
    [],
  );

  if (!confirmation) return null;

  const displayError = localError || error;

  return (
    <Dialog open={isOpen} onOpenChange={(open) => { if (!open) onReject(); }}>
      <DialogContent
        data-testid="pin-dialog"
        className="bg-[var(--color-surface-1)] border-[var(--color-border)] max-w-sm"
        showCloseButton={false}
      >
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-[var(--color-text-primary)]">
            <ShieldAlert className="w-5 h-5 text-[var(--color-warn)]" />
            Confirm Action
          </DialogTitle>
          <DialogDescription className="text-[var(--color-text-secondary)]">
            {confirmation.description}
          </DialogDescription>
        </DialogHeader>

        <div className="flex items-center gap-2 py-2">
          <Badge
            variant="outline"
            className="text-xs"
            style={{
              color:
                confirmation.tier === "T3"
                  ? "var(--color-loss)"
                  : confirmation.tier === "T2"
                    ? "var(--color-loss)"
                    : "var(--color-warn)",
              borderColor:
                confirmation.tier === "T3"
                  ? "var(--color-loss)"
                  : confirmation.tier === "T2"
                    ? "var(--color-loss)"
                    : "var(--color-warn)",
            }}
          >
            {confirmation.tier}
          </Badge>
          <span className="text-xs text-[var(--color-text-muted)]">
            {confirmation.toolName.replace(/_/g, " ")}
          </span>
        </div>

        {needsPin && (
          <div className="space-y-2">
            <label
              htmlFor="pin-input"
              className="text-xs font-medium text-[var(--color-text-secondary)]"
            >
              Enter 4-digit trading PIN
            </label>
            <Input
              ref={inputRef}
              id="pin-input"
              data-testid="pin-input"
              type="password"
              inputMode="numeric"
              pattern="[0-9]*"
              maxLength={4}
              placeholder="****"
              value={pin}
              onChange={handlePinChange}
              onKeyDown={handleKeyDown}
              className="text-center font-mono tracking-[0.5em] text-lg bg-[var(--color-surface-3)] border-[var(--color-border)]"
              autoComplete="off"
            />
          </div>
        )}

        {displayError && (
          <p
            data-testid="pin-error"
            className="text-xs text-[var(--color-loss)]"
          >
            {displayError}
          </p>
        )}

        <DialogFooter>
          <Button
            variant="ghost"
            size="sm"
            onClick={onReject}
            data-testid="pin-cancel-btn"
          >
            Cancel
          </Button>
          <Button
            variant="default"
            size="sm"
            onClick={handleConfirm}
            data-testid="pin-confirm-btn"
            disabled={needsPin && pin.length !== 4}
          >
            {needsPin ? "Confirm with PIN" : "Confirm"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
