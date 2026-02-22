import { useState, useRef, useEffect, type KeyboardEvent } from "react";
import { clsx } from "clsx";
import Modal from "@/components/ui/Modal";
import Button from "@/components/ui/Button";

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
      // Focus first input when modal opens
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
    // Only allow digits
    if (value && !/^\d$/.test(value)) return;

    setError(false);
    const newPin = [...pin];
    newPin[index] = value;
    setPin(newPin);

    // Auto-focus next input
    if (value && index < length - 1) {
      inputRefs.current[index + 1]?.focus();
    }

    // Auto-submit when last digit is entered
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
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      size="sm"
      actions={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            onClick={handleSubmit}
            disabled={pin.join("").length !== length}
          >
            Submit
          </Button>
        </>
      }
    >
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
              className={clsx(
                "h-12 w-12 rounded-lg border-2 bg-surface-700 text-center text-xl font-semibold text-slate-200 transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 focus:ring-offset-surface-800",
                error
                  ? "border-red-500"
                  : pin[index]
                    ? "border-indigo-500"
                    : "border-slate-600"
              )}
              aria-label={`PIN digit ${index + 1}`}
            />
          ))}
        </div>
        {error && (
          <p className="text-center text-sm text-red-400">
            Invalid PIN. Please try again.
          </p>
        )}
      </div>
    </Modal>
  );
};

export default PinChallenge;
