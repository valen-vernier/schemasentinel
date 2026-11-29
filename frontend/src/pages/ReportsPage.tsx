import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, saveBlob } from '@/api/client';
import { Layout } from '@/components/Layout';
import { useAuthStore } from '@/store/auth';

export function ReportsPage() {
  const orgId = useAuthStore((state) => state.orgId);
  const queryClient = useQueryClient();
  const [connectionId, setConnectionId] = useState('');
  const [scanId, setScanId] = useState('');
  const connections = useQuery({
    queryKey: ['connections', orgId],
    queryFn: () => api.connections(orgId ?? ''),
    enabled: Boolean(orgId),
  });
  const trends = useQuery({
    queryKey: ['trends', connectionId],
    queryFn: () => api.trends(connectionId),
    enabled: Boolean(connectionId),
  });
  const reports = useQuery({
    queryKey: ['reports', scanId],
    queryFn: () => api.reports(scanId),
    enabled: Boolean(scanId),
  });
  const generate = useMutation({
    mutationFn: (format: 'html' | 'pdf' | 'xlsx') => api.createReport(scanId, format),
    onSuccess: async () => queryClient.invalidateQueries({ queryKey: ['reports', scanId] }),
  });

  const download = async (reportId: string, format: string) => {
    const blob = await api.downloadReport(reportId);
    saveBlob(blob, `schemasentinel-${reportId}.${format}`);
  };

  return (
    <Layout>
      <h1 className="text-2xl font-semibold">Informes</h1>
      <section className="card mt-6 grid gap-4 md:grid-cols-2">
        <label className="block text-sm">
          Conexión
          <select
            className="input mt-1"
            value={connectionId}
            onChange={(event) => {
              setConnectionId(event.target.value);
              setScanId('');
            }}
          >
            <option value="">Seleccionar…</option>
            {connections.data?.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-sm">
          Auditoría completada
          <select className="input mt-1" value={scanId} onChange={(event) => setScanId(event.target.value)}>
            <option value="">Seleccionar…</option>
            {trends.data?.map((item) => (
              <option key={item.scan_id} value={item.scan_id}>
                {item.started_at.slice(0, 19)} · {item.score?.toFixed(0) ?? '-'}
              </option>
            ))}
          </select>
        </label>
      </section>

      {scanId && (
        <section className="card mt-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold">Artifactos disponibles</h2>
            <div className="flex gap-2">
              {(['html', 'pdf', 'xlsx'] as const).map((format) => (
                <button className="button-secondary" key={format} onClick={() => generate.mutate(format)} type="button">
                  Generar {format.toUpperCase()}
                </button>
              ))}
            </div>
          </div>
          <ul className="mt-4 space-y-2">
            {reports.data?.map((report) => (
              <li className="flex items-center justify-between" key={report.id}>
                <span className="text-sm">{report.format.toUpperCase()} · {report.created_at.slice(0, 19)}</span>
                <button className="text-indigo-600" onClick={() => void download(report.id, report.format)} type="button">
                  Descargar
                </button>
              </li>
            ))}
            {reports.data?.length === 0 && <li className="text-sm text-slate-500">Todavía no hay informes.</li>}
          </ul>
        </section>
      )}
    </Layout>
  );
}
