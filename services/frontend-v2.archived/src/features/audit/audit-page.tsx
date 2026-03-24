import { useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { ScrollText, FileBarChart, ChevronLeft, ChevronRight } from "lucide-react";
import { toast } from "sonner";
import { auditApi } from "@/api/endpoints/audit";
import type { AuditQuery, ComplianceReport } from "@/types/audit";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatISTDate } from "@/lib/formatters";

export default function AuditPage() {
  const [page, setPage] = useState(1);
  const [userFilter, setUserFilter] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [report, setReport] = useState<ComplianceReport | null>(null);

  const query: AuditQuery = {
    page,
    page_size: 25,
    username: userFilter || undefined,
    action: actionFilter || undefined,
    start_date: startDate || undefined,
    end_date: endDate || undefined,
  };

  const { data: auditPage, isLoading } = useQuery({
    queryKey: ["audit-log", query],
    queryFn: () => auditApi.list(query).then((r) => r.data),
  });

  const reportMutation = useMutation({
    mutationFn: () => auditApi.generateComplianceReport(startDate || "2026-01-01", endDate || new Date().toISOString().slice(0, 10)).then((r) => r.data),
    onSuccess: (data) => { setReport(data); toast.success("Compliance report generated"); },
    onError: () => { toast.error("Failed to generate report"); },
  });

  const totalPages = auditPage?.total_pages ?? 0;

  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ScrollText size={20} className="text-[var(--color-primary)]" />
          <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">Audit Log</h1>
        </div>
        <Button size="sm" onClick={() => reportMutation.mutate()} disabled={reportMutation.isPending}>
          <FileBarChart size={14} /> Compliance Report
        </Button>
      </div>

      {/* Filters */}
      <Card className="bg-[var(--color-surface-1)]">
        <CardContent className="pt-4 pb-4">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="space-y-1"><Label className="text-xs">User</Label><Input value={userFilter} onChange={(e) => { setUserFilter(e.target.value); setPage(1); }} placeholder="Filter by user" className="h-8 text-sm" /></div>
            <div className="space-y-1"><Label className="text-xs">Action</Label><Input value={actionFilter} onChange={(e) => { setActionFilter(e.target.value); setPage(1); }} placeholder="Filter by action" className="h-8 text-sm" /></div>
            <div className="space-y-1"><Label className="text-xs">Start Date</Label><Input type="date" value={startDate} onChange={(e) => { setStartDate(e.target.value); setPage(1); }} className="h-8 text-sm" /></div>
            <div className="space-y-1"><Label className="text-xs">End Date</Label><Input type="date" value={endDate} onChange={(e) => { setEndDate(e.target.value); setPage(1); }} className="h-8 text-sm" /></div>
          </div>
        </CardContent>
      </Card>

      {/* Compliance Report */}
      {report && (
        <Card className="bg-[var(--color-surface-1)] border-[var(--color-primary)]/30">
          <CardHeader className="py-3"><CardTitle className="text-sm">Compliance Report - {report.period_start} to {report.period_end}</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Total Orders</p><p className="text-sm font-mono text-[var(--color-text-primary)]">{report.total_orders}</p></div>
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Algo ID Coverage</p><p className="text-sm font-mono text-[var(--color-profit)]">{(report.algo_id_coverage * 100).toFixed(1)}%</p></div>
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">OTR Violations</p><p className="text-sm font-mono" style={{ color: report.otr_violations > 0 ? "var(--color-loss)" : "var(--color-profit)" }}>{report.otr_violations}</p></div>
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Kill Switch Events</p><p className="text-sm font-mono text-[var(--color-text-primary)]">{report.kill_switch_events}</p></div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Audit Table */}
      {isLoading ? <LoadingSkeleton rows={10} /> : !auditPage || auditPage.entries.length === 0 ? (
        <EmptyState icon={<ScrollText size={32} />} title="No audit entries" description="Audit log entries will appear here as the system operates." />
      ) : (
        <Card className="bg-[var(--color-surface-1)]">
          <CardContent className="pt-4">
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead><tr className="border-b border-[var(--color-surface-3)]">
                  <th className="text-left py-2 px-3 font-medium text-[var(--color-text-muted)]">Timestamp</th>
                  <th className="text-left py-2 px-3 font-medium text-[var(--color-text-muted)]">User</th>
                  <th className="text-left py-2 px-3 font-medium text-[var(--color-text-muted)]">Action</th>
                  <th className="text-left py-2 px-3 font-medium text-[var(--color-text-muted)]">Resource</th>
                  <th className="text-left py-2 px-3 font-medium text-[var(--color-text-muted)]">Details</th>
                </tr></thead>
                <tbody>
                  {auditPage.entries.map((entry) => (
                    <tr key={entry.id} className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)] even:bg-[var(--color-surface-2)]/30">
                      <td className="py-1.5 px-3 font-mono text-[var(--color-text-secondary)]">{formatISTDate(entry.timestamp)}</td>
                      <td className="py-1.5 px-3 text-[var(--color-text-primary)]">{entry.username}</td>
                      <td className="py-1.5 px-3"><Badge variant="outline" className="text-[10px]">{entry.action}</Badge></td>
                      <td className="py-1.5 px-3 font-mono text-[var(--color-text-secondary)]">{entry.resource_type}:{entry.resource_id}</td>
                      <td className="py-1.5 px-3 text-[var(--color-text-secondary)] max-w-xs truncate">{JSON.stringify(entry.details)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between mt-3 text-xs text-[var(--color-text-muted)]">
              <span>{auditPage.total} total entries</span>
              <div className="flex items-center gap-2">
                <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}><ChevronLeft size={14} /></Button>
                <span>Page {page} of {totalPages}</span>
                <Button size="sm" variant="ghost" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}><ChevronRight size={14} /></Button>
              </div>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
