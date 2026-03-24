import api from "@/api/client";
import type { AuditPage, AuditQuery, ComplianceReport } from "@/types/audit";

export const auditApi = {
  list: (params?: AuditQuery) =>
    api.get<AuditPage>("/audit-log/", { params }),
  generateComplianceReport: (startDate: string, endDate: string) =>
    api.post<ComplianceReport>("/audit-log/compliance-report", {
      start_date: startDate,
      end_date: endDate,
    }),
};
