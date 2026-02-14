import { clsx } from "clsx";
import { AlertCircle, CheckCircle, Info, X, XCircle } from "lucide-react";

export type ToastVariant = "success" | "error" | "warning" | "info";

export interface ToastProps {
  variant: ToastVariant;
  message: string;
  onClose: () => void;
}

const variantStyles: Record<ToastVariant, { border: string; icon: React.ReactNode }> = {
  success: {
    border: "border-l-emerald-500",
    icon: <CheckCircle className="h-5 w-5 text-emerald-500" aria-hidden />,
  },
  error: {
    border: "border-l-red-500",
    icon: <XCircle className="h-5 w-5 text-red-500" aria-hidden />,
  },
  warning: {
    border: "border-l-amber-500",
    icon: <AlertCircle className="h-5 w-5 text-amber-500" aria-hidden />,
  },
  info: {
    border: "border-l-sky-500",
    icon: <Info className="h-5 w-5 text-sky-500" aria-hidden />,
  },
};

const Toast = ({ variant, message, onClose }: ToastProps) => {
  const { border, icon } = variantStyles[variant];

  return (
    <div className="fixed bottom-4 right-4 z-50">
      <div
        className={clsx(
          "flex items-start gap-3 rounded-lg border border-slate-700/50 border-l-4 bg-surface-800 p-4 shadow-lg",
          border
        )}
        role="alert"
      >
      <div className="shrink-0">{icon}</div>
      <p className="min-w-0 flex-1 text-sm text-slate-200">{message}</p>
      <button
        type="button"
        onClick={onClose}
        className="shrink-0 rounded p-1 text-slate-400 transition-colors hover:bg-surface-700 hover:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
        aria-label="Close"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
    </div>
  );
};

export default Toast;
