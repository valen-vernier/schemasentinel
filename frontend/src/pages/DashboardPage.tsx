import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '@/api/client';
import { Layout } from '@/components/Layout';
import { useAuthStore } from '@/store/auth';

export function DashboardPage() {
  const orgId = useAuthStore((state) => state.orgId);
  const connections = useQuery({
    queryKey: ['connections', orgId],
    queryFn: () => api.connections(orgId ?? ''),
    enabled: Boolean(orgId),
  });
  const first = connections.data?.[0];
  const trends = useQuery({
    queryKey: ['trends', first?.id],
    queryFn: () => api.trends(first?.id ?? ''),
    enabled: Boolean(first),
  });
  const latest = trends.data?.[trends.data.length - 1];
  const findings = useQuery({
    queryKey: ['findings', latest?.scan_id],
    queryFn: () => api.findings(latest?.scan_id ?? ''),
    enabled: Boolean(latest),
  });

  return (
    <Layout>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Panel de salud</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">Evolución del puntaje y hallazgos recientes.</p>
        </div>
        <Link className="button" to="/connections">
          Nueva auditoría
        </Link>
      </div>

      {connections.isLoading && <p className="mt-6">Cargando conexiones…</p>}
      {connections.data?.length === 0 && (
        <div className="card mt-6">
          <p>No hay conexiones configuradas.</p>
          <Link className="mt-3 inline-block text-indigo-600" to="/connections">
            Crear una conexión
          </Link>
        </div>
      )}

      {first && (
        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <section className="card lg:col-span-2">
            <h2 className="mb-4 font-semibold">Puntaje histórico · {first.name}</h2>
            {trends.data?.length ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trends.data.map((point) => ({ ...point, fecha: point.started_at.slice(0, 10) }))}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="fecha" />
                    <YAxis domain={[0, 100]} />
                    <Tooltip />
                    <Line type="monotone" dataKey="score" stroke="#4f46e5" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-sm text-slate-500">Todavía no hay auditorías completadas.</p>
            )}
          </section>
          <section className="card">
            <h2 className="mb-4 font-semibold">Último hallazgo</h2>
            {latest && (
              <p className="text-3xl font-semibold text-indigo-600 dark:text-indigo-400">
                {latest.score?.toFixed(0) ?? '-'}
              </p>
            )}
            {findings.data?.[0] && (
              <div className="mt-4">
                <p className="font-medium">{findings.data[0].title}</p>
                <p className="mt-1 text-sm text-slate-500">{findings.data[0].object_ref}</p>
                <Link className="mt-3 inline-block text-indigo-600" to={`/scans/${latest?.scan_id}`}>
                  Ver auditoría
                </Link>
              </div>
            )}
          </section>
        </div>
      )}
    </Layout>
  );
}
