import { useState, useRef, useEffect, type KeyboardEvent } from "react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

export interface PinChallengeProps {
  open: boolean;
  onClose: () => void;
  onSubmit: (pin: string) => void;
  title?: string;
  length?: 4 | 5 | 6;
}

const PinChallenge = ({
  open,
  onClose,
  onSubmit,
  title = "Enter PIN",
  length = 6,
}: PinChallengeProps) => {
  const [pin, setPin] = useState<string[]>(Array(length).fill(""));
  const [error, setError] = useState(false);
  const inputRefs = useRef<(HTMLInputElement | null)[]>([]);

  useEffect(() => {
    if (open) {
      setPin(Array(length).fill(""));
      setError(false);
      setTimeout(() => inputRefs.current[0]?.focus(), 100);
    }
  }, [open, length]);

  useEffect(() => {
    if (error) {
      setPin(Array(length).fill(""));
      inputRefs.current[0]?.focus();
    }
  }, [error, length]);

  const handleChange = (index: number, value: string) => {
    if (value && !/^\d$/.test(value)) return;

    setError(false);
    const newPin = [...pin];
    newPin[index] = value;
    setPin(newPin);

    if (value && index < length - 1) {
      inputRefs.current[index + 1]?.focus();
    }

    if (value && index === length - 1) {
      const fullPin = newPin.join("");
      if (fullPin.length === length) {
        onSubmit(fullPin);
      }
    }
  };

  const handleKeyDown = (index: number, e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Backspace" && !pin[index] && index > 0) {
      inputRefs.current[index - 1]?.focus();
    }

    if (e.key === "Enter") {
      const fullPin = pin.join("");
      if (fullPin.length === length) {
        onSubmit(fullPin);
      }
    }
  };

  const handlePaste = (e: React.ClipboardEvent) => {
    e.preventDefault();
    const pastedData = e.clipboardData.getData("text").trim();
    const digits = pastedData.replace(/\D/g, "").slice(0, length);

    if (digits.length === length) {
      const newPin = digits.split("");
      setPin(newPin);
      inputRefs.current[length - 1]?.focus();
      onSubmit(digits);
    }
  };

  const handleSubmit = () => {
    const fullPin = pin.join("");
    if (fullPin.length === length) {
      onSubmit(fullPin);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>

        <div className="py-4">
          <div className="mb-4 flex justify-center gap-2" onPaste={handlePaste}>
            {Array.from({ length }).map((_, index) => (
              <input
                key={index}
                ref={(el) => { inputRefs.current[index] = el; }}
                type="text"
                inputMode="numeric"
                maxLength={1}
                value={pin[index]}
                onChange={(e) => handleChange(index, e.target.value)}
                onKeyDown={(e) => handleKeyDown(index, e)}
                className={cn(
                  "h-12 w-12 rounded-lg border-2 bg-secondary text-center text-xl font-semibold text-foreground transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2 focus:ring-offset-background",
                  error
                    ? "border-destructive"
                    : pin[index]
                      ? "border-primary"
                      : "border-border",
                )}
                aria-label={`PIN digit ${index + 1}`}
              />
            ))}
          </div>
          {error && (
            <p className="text-center text-sm text-destructive">
              Invalid PIN. Please try again.
            </p>
          )}
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            onClick={handleSubmit}
            disabled={pin.join("").length !== length}
          >
            Submit
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default PinChallenge;
