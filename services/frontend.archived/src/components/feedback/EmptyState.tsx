import type { ReactNode } from "react";

export interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
}

const EmptyState = ({
  icon,
  title,
  description,
  action,
}: EmptyStateProps) => {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-center">
      {icon && (
        <div className="mb-4 rounded-full bg-surface-700/50 p-4 text-slate-400">
          {icon}
        </div>
      )}
      <h3 className="mb-2 text-lg font-semibold text-slate-200">{title}</h3>
      {description && (
        <p className="mb-6 max-w-md text-sm text-slate-400">{description}</p>
      )}
      {action && <div>{action}</div>}
    </div>
  );
};

export default EmptyState;
