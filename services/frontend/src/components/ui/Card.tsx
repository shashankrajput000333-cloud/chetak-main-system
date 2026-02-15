import { clsx } from "clsx";
import type { ReactNode } from "react";

export interface CardProps {
  title?: ReactNode;
  children: ReactNode;
  actions?: ReactNode;
  className?: string;
}

const Card = ({ title, children, actions, className }: CardProps) => {
  return (
    <div
      className={clsx(
        "rounded-xl border border-slate-700/50 bg-surface-800 p-5",
        className
      )}
    >
      {title && (
        <div className="mb-4 flex items-center justify-between border-b border-slate-700/50 pb-4">
          <h3 className="text-base font-semibold text-slate-200">{title}</h3>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </div>
  );
};

export default Card;
