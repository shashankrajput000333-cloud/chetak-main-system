import { clsx } from "clsx";
import { forwardRef, type InputHTMLAttributes } from "react";
import type { LucideIcon } from "lucide-react";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  icon?: LucideIcon;
}

const Input = forwardRef<HTMLInputElement, InputProps>(
  (
    {
      label,
      error,
      icon: Icon,
      type = "text",
      className,
      id,
      ...props
    },
    ref
  ) => {
    const inputId = id ?? label?.toLowerCase().replace(/\s+/g, "-");

    return (
      <div className="w-full">
        {label && (
          <label
            htmlFor={inputId}
            className="mb-1.5 block text-sm font-medium text-slate-200"
          >
            {label}
          </label>
        )}
        <div className="relative">
          {Icon && (
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400">
              <Icon className="h-4 w-4" aria-hidden />
            </span>
          )}
          <input
            ref={ref}
            id={inputId}
            type={type}
            className={clsx(
              "w-full rounded-lg border bg-surface-800 py-2.5 text-slate-200 placeholder-slate-500 transition-colors",
              "focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-0 focus:ring-offset-surface-900",
              "disabled:cursor-not-allowed disabled:opacity-50",
              Icon ? "pl-10 pr-3" : "px-3",
              error
                ? "border-red-500 focus:border-red-500 focus:ring-red-500"
                : "border-slate-700 hover:border-slate-600",
              className
            )}
            aria-invalid={!!error}
            aria-describedby={error ? `${inputId}-error` : undefined}
            {...props}
          />
        </div>
        {error && (
          <p
            id={`${inputId}-error`}
            className="mt-1.5 text-sm text-red-500"
            role="alert"
          >
            {error}
          </p>
        )}
      </div>
    );
  }
);

Input.displayName = "Input";

export default Input;
