import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { api, saveBlob } from '@/api/client';
import type { AnalyzerStatus, Finding, Scan, ScanProgress } from '@/api/types';
import { Layout } from '@/components/Layout';
import { useAuthStore } from '@/store/auth';

const severities: Array<Finding['severity'] | 'all'> = ['all', 'critical', 'high', 'medium', 'low'];

export function ScanDetailPage() {
  const { id = '' } = useParams();
  const token = useAuthStore((state) => state.token);
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<Finding['severity'] | 'all'>('all');
  const scan = useQuery({ queryKey: ['scan', id], queryFn: () => api.scan(id), enabled: Boolean(id) });
  const findings = useQuery({
    queryKey: ['findings', id],
    queryFn: () => api.findings(id),
    enabled: Boolean(id) && scan.data?.status === 'done',
  });
  const statuses = useQuery({
    queryKey: ['analyzer-status', id],
    queryFn: () => api.analyzerStatus(id),
    enabled: Boolean(id) && scan.data?.status === 'done',
  });
  const reports = useQuery({
    queryKey: ['reports', id],
    queryFn: () => api.reports(id),
    enabled: Boolean(id) && scan.data?.status === 'done',
  });

  useEffect(() => {
    if (!id || !token) return;
    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const socket = new WebSocket(`${protocol}://${window.location.host}/api/v1/ws/scans/${id}/progress?token=${token}`);
    socket.onmessage = (event: MessageEvent<string>) => {
      const parsed: unknown = JSON.parse(event.data);
      const progress = parsed as ScanProgress;
      queryClient.setQueryData<Scan>(['scan', id], (previous) =>
        previous
          ? {
              ...previous,
              status: progress.status,
              stage: progress.stage,
              progress: progress.progress,
              score: progress.score,
            }
          : previous,
      );
      if (progress.status === 'done') {
        void queryClient.invalidateQueries({ queryKey: ['findings', id] });
        void queryClient.invalidateQueries({ queryKey: ['analyzer-status', id] });
        void queryClient.invalidateQueries({ queryKey: ['reports', id] });
      }
    };
    return () => socket.close();
  }, [id, token, queryClient]);

  const generate = useMutation({
    mutationFn: (format: 'html' | 'pdf' | 'xlsx') => api.createReport(id, format),
    onSuccess: async () => queryClient.invalidateQueries({ queryKey: ['reports', id] }),
  });

  const download = async (reportId: string, format: string) => {
    const blob = await api.downloadReport(reportId);
    saveBlob(blob, `schemasentinel-${reportId}.${format}`);
  };

  const visible = findings.data?.filter((item) => filter === 'all' || item.severity === filter) ?? [];

  return (
    <Layout>
      <Link className="text-indigo-600" to="/connections">
        ← Conexiones
      </Link>
      <h1 className="mt-3 text-2xl font-semibold">Auditoría</h1>
      {scan.data && (
        <section className="card mt-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium">Estado: {scan.data.status}</p>
              <p className="text-sm text-slate-500">Etapa: {scan.data.stage}</p>
            </div>
            <p className="text-3xl font-semibold text-indigo-600 dark:text-indigo-400">
              {scan.data.score?.toFixed(0) ?? '-'}
            </p>
          </div>
          <div className="mt-4 h-2 overflow-hidden rounded bg-slate-200 dark:bg-slate-800">
            <div className="h-full bg-indigo-600" style={{ width: `${scan.data.progress}%` }} />
          </div>
        </section>
      )}

      {findings.data && (
        <section className="mt-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-semibold">Hallazgos ({visible.length})</h2>
            <select className="input w-auto" value={filter} onChange={(event) => setFilter(event.target.value as typeof filter)}>
              {severities.map((item) => (
                <option key={item} value={item}>
                  {item === 'all' ? 'Todas las severidades' : item}
                </option>
              ))}
            </select>
          </div>
          <div className="mt-3 space-y-3">
            {visible.map((item) => (
              <article className="card" key={item.id}>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-medium">{item.title}</p>
                    <p className="text-sm text-slate-500">{item.object_ref} · {item.rule_id}</p>
                  </div>
                  <span className={`rounded px-2 py-1 text-xs badge-${item.severity}`}>{item.severity}</span>
                </div>
                <p className="mt-2 text-sm">{item.description}</p>
                <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">Recomendación: {item.recommendation}</p>
              </article>
            ))}
          </div>
        </section>
      )}

      {statuses.data && statuses.data.length > 0 && (
        <section className="card mt-6">
          <h2 className="font-semibold">Análisis omitidos</h2>
          <ul className="mt-3 space-y-1 text-sm">
            {statuses.data.map((item: AnalyzerStatus) => (
              <li key={item.id}>{item.rule_id} — No analizado: {item.reason}</li>
            ))}
          </ul>
        </section>
      )}

      {scan.data?.status === 'done' && (
        <section className="card mt-6">
          <h2 className="font-semibold">Informes</h2>
          <div className="mt-3 flex flex-wrap gap-2">
            {(['html', 'pdf', 'xlsx'] as const).map((format) => (
              <button
                className="button-secondary"
                key={format}
                onClick={() => generate.mutate(format)}
                type="button"
              >
                Generar {format.toUpperCase()}
              </button>
            ))}
          </div>
          <ul className="mt-4 space-y-2">
            {reports.data?.map((report) => (
              <li className="flex items-center justify-between" key={report.id}>
                <span className="text-sm">{report.format.toUpperCase()} · {report.created_at.slice(0, 16)}</span>
                <button className="text-indigo-600" onClick={() => void download(report.id, report.format)} type="button">
                  Descargar
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </Layout>
  );
}
