import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ClipboardList, Search, Filter } from "lucide-react";
import { z } from "zod";
import api from "@/api/client";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";

const AuditEntrySchema = z.object({
  id: z.number().optional(),
  action: z.string(),
  user_id: z.number().nullable().optional(),
  username: z.string().default(""),
  ip_address: z.string().default(""),
  resource_type: z.string().default(""),
  resource_id: z.string().default(""),
  result: z.string().default("success"),
  created_at: z.string().default(""),
});
type AuditEntry = z.infer<typeof AuditEntrySchema> & { user: string; timestamp: string };

const ACTION_OPTIONS = [
  { value: "", label: "All Actions" },
  { value: "LOGIN", label: "Login" },
  { value: "LOGOUT", label: "Logout" },
  { value: "ORDER_PLACED", label: "Order Placed" },
  { value: "ORDER_CANCELLED", label: "Order Cancelled" },
  { value: "STRATEGY_CREATED", label: "Strategy Created" },
  { value: "CONFIG_CHANGED", label: "Config Changed" },
  { value: "KILL_SWITCH", label: "Kill Switch" },
];

export default function AuditPage() {
  const [search, setSearch] = useState("");
  const [actionFilter, setActionFilter] = useState("");

  const { data: entries, isLoading } = useQuery({
    queryKey: ["audit", "log", search, actionFilter],
    queryFn: async () => {
      const params: Record<string, string> = {};
      if (search) params.search = search;
      if (actionFilter) params.action = actionFilter;
      const resp = await api.get("/api/v1/audit-log", { params });
      const raw = resp.data.entries ?? [];
      return raw.map((e: Record<string, unknown>) => ({
        ...AuditEntrySchema.parse(e),
        user: (e.username as string) || `user:${e.user_id ?? ""}`,
        timestamp: (e.created_at as string) || "",
      })) as AuditEntry[];
    },
  });

  const filtered = (entries ?? []).filter((e) => {
    if (search && !e.user.includes(search) && !e.action.includes(search) && !e.resource_type.includes(search)) return false;
    if (actionFilter && e.action !== actionFilter) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <ClipboardList className="h-6 w-6" /> Audit Log
      </h1>

      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            placeholder="Search by user, action, resource..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
        <Select value={actionFilter} onValueChange={setActionFilter}>
          <SelectTrigger className="w-48">
            <Filter className="mr-2 h-4 w-4" />
            <SelectValue placeholder="All Actions" />
          </SelectTrigger>
          <SelectContent>
            {ACTION_OPTIONS.map((o) => (
              <SelectItem key={o.value || "all"} value={o.value || " "}>{o.label}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="space-y-2 p-4">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-8 w-full" />
              ))}
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Timestamp</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>User</TableHead>
                  <TableHead>IP</TableHead>
                  <TableHead>Resource</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={5} className="py-8 text-center text-muted-foreground">
                      No audit entries found.
                    </TableCell>
                  </TableRow>
                ) : filtered.map((e, i) => (
                  <TableRow key={i}>
                    <TableCell className="font-mono text-xs text-muted-foreground">{e.timestamp}</TableCell>
                    <TableCell>
                      <Badge variant="secondary">{e.action}</Badge>
                    </TableCell>
                    <TableCell className="text-sm">{e.user}</TableCell>
                    <TableCell className="font-mono text-xs text-muted-foreground">{e.ip_address}</TableCell>
                    <TableCell className="text-sm">{e.resource_type}{e.resource_id ? `:${e.resource_id}` : ""}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
