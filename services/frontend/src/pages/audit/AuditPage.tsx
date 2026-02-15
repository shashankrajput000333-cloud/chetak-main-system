import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ClipboardList, Search, Filter } from 'lucide-react';
import { z } from 'zod';
import api from '@/api/client';

const AuditEntrySchema = z.object({
  id: z.number().optional(),
  action: z.string(),
  user_id: z.number().nullable().optional(),
  username: z.string().default(''),
  ip_address: z.string().default(''),
  resource_type: z.string().default(''),
  resource_id: z.string().default(''),
  result: z.string().default('success'),
  created_at: z.string().default(''),
});
type AuditEntry = z.infer<typeof AuditEntrySchema> & { user: string; timestamp: string };

export default function AuditPage() {
  const [search, setSearch] = useState('');
  const [actionFilter, setActionFilter] = useState('');

  const { data: entries, isLoading } = useQuery({
    queryKey: ['audit', 'log', search, actionFilter],
    queryFn: async () => {
      const params: Record<string, string> = {};
      if (search) params.search = search;
      if (actionFilter) params.action = actionFilter;
      const resp = await api.get('/api/v1/audit-log', { params });
      const raw = resp.data.entries ?? [];
      return raw.map((e: Record<string, unknown>) => ({
        ...AuditEntrySchema.parse(e),
        user: (e.username as string) || `user:${e.user_id ?? ''}`,
        timestamp: (e.created_at as string) || '',
      })) as AuditEntry[];
    },
  });

  const filtered = (entries ?? []).filter((e) => {
    if (search && !e.user.includes(search) && !e.action.includes(search) && !e.resource_type.includes(search)) {
      return false;
    }
    if (actionFilter && e.action !== actionFilter) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-xl font-bold text-slate-100">
        <ClipboardList className="h-6 w-6 text-blue-400" /> Audit Log
      </h1>

      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-2 top-2 h-4 w-4 text-slate-400" />
          <input type="text" placeholder="Search by user, action, resource..." value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded border border-slate-600 bg-slate-800 py-1.5 pl-8 pr-3 text-sm text-slate-200 placeholder-slate-500" />
        </div>
        <div className="relative">
          <Filter className="absolute left-2 top-2 h-4 w-4 text-slate-400" />
          <select value={actionFilter} onChange={(e) => setActionFilter(e.target.value)}
            className="rounded border border-slate-600 bg-slate-800 py-1.5 pl-8 pr-6 text-sm text-slate-200">
            <option value="">All Actions</option>
            <option value="LOGIN">Login</option>
            <option value="LOGOUT">Logout</option>
            <option value="ORDER_PLACED">Order Placed</option>
            <option value="ORDER_CANCELLED">Order Cancelled</option>
            <option value="STRATEGY_CREATED">Strategy Created</option>
            <option value="CONFIG_CHANGED">Config Changed</option>
            <option value="KILL_SWITCH">Kill Switch</option>
          </select>
        </div>
      </div>

      <div className="rounded-lg border border-slate-700 bg-slate-800">
        {isLoading ? (
          <div className="p-4 text-center text-sm text-slate-400">Loading audit log...</div>
        ) : filtered.length === 0 ? (
          <div className="p-4 text-center text-sm text-slate-400">No audit entries found.</div>
        ) : (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-slate-600 text-slate-400">
                <th className="px-3 py-2 text-left">Timestamp</th>
                <th className="px-3 py-2 text-left">Action</th>
                <th className="px-3 py-2 text-left">User</th>
                <th className="px-3 py-2 text-left">IP</th>
                <th className="px-3 py-2 text-left">Resource</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((e, i) => (
                <tr key={i} className="border-b border-slate-700 hover:bg-slate-750">
                  <td className="px-3 py-1.5 font-mono text-slate-400">{e.timestamp}</td>
                  <td className="px-3 py-1.5">
                    <span className="rounded bg-blue-500/20 px-1.5 py-0.5 text-blue-400">{e.action}</span>
                  </td>
                  <td className="px-3 py-1.5 text-slate-300">{e.user}</td>
                  <td className="px-3 py-1.5 font-mono text-slate-400">{e.ip_address}</td>
                  <td className="px-3 py-1.5 text-slate-300">
                    {e.resource_type}{e.resource_id ? `:${e.resource_id}` : ''}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
