import { clsx } from "clsx";
import { Loader2 } from "lucide-react";

export type SpinnerSize = "sm" | "md" | "lg";

export interface LoadingSpinnerProps {
  size?: SpinnerSize;
  fullPage?: boolean;
}

const sizeStyles: Record<SpinnerSize, string> = {
  sm: "h-4 w-4",
  md: "h-8 w-8",
  lg: "h-12 w-12",
};

const LoadingSpinner = ({
  size = "md",
  fullPage = false,
}: LoadingSpinnerProps) => {
  const spinner = (
    <Loader2
      className={clsx("animate-spin text-indigo-500", sizeStyles[size])}
      aria-label="Loading"
    />
  );

  if (fullPage) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-surface-900">
        {spinner}
      </div>
    );
  }

  return <div className="flex items-center justify-center">{spinner}</div>;
};

export default LoadingSpinner;
