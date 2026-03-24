import { AgGridReact, type AgGridReactProps } from "ag-grid-react";
import { useAgGridTheme } from "@/hooks/use-ag-grid-theme";
import { ClientSideRowModelModule, CommunityFeaturesModule, ModuleRegistry } from "ag-grid-community";

ModuleRegistry.registerModules([ClientSideRowModelModule, CommunityFeaturesModule]);

interface BaseGridProps<T> extends AgGridReactProps<T> {
  className?: string;
}

export function BaseGrid<T>({ className = "", ...props }: BaseGridProps<T>) {
  const theme = useAgGridTheme();

  return (
    <div className={`ag-theme-alpine-dark ${className}`} style={{ width: "100%" }}>
      <AgGridReact<T>
        rowHeight={theme.rowHeight}
        headerHeight={theme.headerHeight}
        domLayout="autoHeight"
        animateRows={false}
        suppressMovableColumns
        {...props}
      />
    </div>
  );
}
