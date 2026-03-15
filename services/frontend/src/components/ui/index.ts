// ──────────────────────────────────────────────────────────────
// shadcn/ui barrel exports
// Import directly: import { Button } from "@/components/ui/button"
// This barrel is for convenience only.
// ──────────────────────────────────────────────────────────────
export { Button, buttonVariants } from "./button";
export { Badge, badgeVariants } from "./badge";
export { Input } from "./input";
export { Label } from "./label";
export { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "./card";
export { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectSeparator, SelectTrigger, SelectValue } from "./select";
export { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogOverlay, DialogPortal, DialogTitle, DialogTrigger } from "./dialog";
export { Tabs, TabsContent, TabsList, TabsTrigger } from "./tabs";
export { Table, TableBody, TableCaption, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "./table";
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
export {
  Command, CommandDialog, CommandEmpty, CommandGroup,
  CommandInput, CommandItem, CommandList, CommandSeparator, CommandShortcut,
} from "./command";
export { Toaster } from "./sonner";

// ──────────────────────────────────────────────────────────────
// Legacy components (kept during migration — will be removed)
// ──────────────────────────────────────────────────────────────
export { default as Modal } from "./Modal";
export type { ModalProps, ModalSize } from "./Modal";
export { default as StatCard } from "./StatCard";
export type { StatCardProps, DeltaType } from "./StatCard";
export { default as Toast } from "./Toast";
export type { ToastProps, ToastVariant } from "./Toast";
export { default as Sidebar } from "./Sidebar";
export type { SidebarProps, SidebarItem } from "./Sidebar";

// ──────────────────────────────────────────────────────────────
// Atmospheric / Aceternity-style components (v3.0 visual polish)
// ──────────────────────────────────────────────────────────────
export { AuroraBackground } from "./aurora-background";
export { Spotlight } from "./spotlight";
export { MovingBorder } from "./moving-border";
export { CardSpotlight } from "./card-spotlight";
export { FocusCards } from "./focus-cards";
export { BentoGrid, BentoGridItem } from "./bento-grid";
export { FloatingDock } from "./floating-dock";
export { TextGenerateEffect } from "./text-generate-effect";
export { AnimatedTabs } from "./animated-tabs";
export { Terminal } from "./terminal";
export { InfiniteMovingCards } from "./infinite-moving-cards";
export { StatsCard, StatsSection } from "./stats-sections";
export { RadialGauge } from "./radial-gauge";
export { GlassmorphismOverlay } from "./glassmorphism-overlay";
export { StaggeredList } from "./staggered-list";
export { NumberTicker } from "./number-ticker";
export { AnimatedList } from "./animated-list";
export { SparkChart } from "./spark-chart";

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
