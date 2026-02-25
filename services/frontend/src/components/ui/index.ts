// ──────────────────────────────────────────────────────────────
// Compat wrappers — backward-compatible APIs for existing pages.
// These map old prop shapes (loading, label, title, columns) to shadcn.
// New code should import directly: import { Button } from "@/components/ui/button"
// ──────────────────────────────────────────────────────────────
export { LegacyButton as Button } from "../compat/legacy-button";
export { LegacyInput as Input } from "../compat/legacy-input";
export { LegacyCard as Card } from "../compat/legacy-card";
export { LegacyBadge as Badge, type LegacyBadgeVariant as BadgeVariant } from "../compat/legacy-badge";
export { LegacyTable as Table } from "../compat/legacy-table";
export { type LegacyTableColumn as TableColumn } from "../compat/legacy-table";
export { LegacySelect as Select } from "../compat/legacy-select";

// ──────────────────────────────────────────────────────────────
// shadcn/ui compositional exports (no conflict with compat wrappers)
// ──────────────────────────────────────────────────────────────
export { CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "./card";
export { SelectContent, SelectGroup, SelectItem, SelectLabel, SelectSeparator, SelectTrigger, SelectValue } from "./select";
export { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogOverlay, DialogPortal, DialogTitle, DialogTrigger } from "./dialog";
export { Tabs, TabsContent, TabsList, TabsTrigger } from "./tabs";
export { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "./tooltip";
export { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "./dropdown-menu";
export { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle, SheetTrigger } from "./sheet";
export { Popover, PopoverContent, PopoverTrigger } from "./popover";
export { ScrollArea, ScrollBar } from "./scroll-area";
export { Skeleton } from "./skeleton";
export { Switch } from "./switch";
export { Separator } from "./separator";
export { Progress } from "./progress";
export { Slider } from "./slider";
export { Toggle, toggleVariants } from "./toggle";
export { ToggleGroup, ToggleGroupItem } from "./toggle-group";
export { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "./accordion";
export { Alert, AlertDescription, AlertTitle } from "./alert";
export { Checkbox } from "./checkbox";
export { Label } from "./label";
export {
  Command, CommandDialog, CommandEmpty, CommandGroup,
  CommandInput, CommandItem, CommandList, CommandSeparator, CommandShortcut,
} from "./command";
export { Toaster } from "./sonner";
export { TableBody, TableCaption, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "./table";
export { buttonVariants } from "./button";
export { badgeVariants } from "./badge";

// ──────────────────────────────────────────────────────────────
// Legacy components (kept during migration)
// ──────────────────────────────────────────────────────────────
export { default as Modal } from "./Modal";
export type { ModalProps, ModalSize } from "./Modal";
export { default as StatCard } from "./StatCard";
export type { StatCardProps, DeltaType } from "./StatCard";
export { default as Toast } from "./Toast";
export type { ToastProps, ToastVariant } from "./Toast";
export { default as Sidebar } from "./Sidebar";
export type { SidebarProps, SidebarItem } from "./Sidebar";

// Feedback components
export { default as ErrorBoundary } from "../feedback/ErrorBoundary";
export { default as LoadingSpinner } from "../feedback/LoadingSpinner";
export type { LoadingSpinnerProps, SpinnerSize } from "../feedback/LoadingSpinner";
export { default as EmptyState } from "../feedback/EmptyState";
export type { EmptyStateProps } from "../feedback/EmptyState";

// Form components
export { default as PinChallenge } from "../forms/PinChallenge";
export type { PinChallengeProps } from "../forms/PinChallenge";
export { default as SymbolPicker } from "../forms/SymbolPicker";
export type { SymbolPickerProps } from "../forms/SymbolPicker";

// Guard components
export { default as RequireRole } from "../guards/RequireRole";
export type { RequireRoleProps } from "../guards/RequireRole";
