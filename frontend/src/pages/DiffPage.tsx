import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { Layout } from '@/components/Layout';
import { useAuthStore } from '@/store/auth';

export function DiffPage() {
  const orgId = useAuthStore((state) => state.orgId);
  const connections = useQuery({
    queryKey: ['connections', orgId],
    queryFn: () => api.connections(orgId ?? ''),
    enabled: Boolean(orgId),
  });
  const [connectionId, setConnectionId] = useState('');
  const snapshots = useQuery({
    queryKey: ['snapshots', connectionId],
    queryFn: () => api.snapshots(connectionId),
    enabled: Boolean(connectionId),
  });
  const [before, setBefore] = useState('');
  const [after, setAfter] = useState('');
  const diff = useQuery({
    queryKey: ['diff', before, after],
    queryFn: () => api.diff(after, before),
    enabled: Boolean(before && after && before !== after),
  });

  const options = snapshots.data ?? [];

  return (
    <Layout>
      <h1 className="text-2xl font-semibold">Comparación de esquemas</h1>
      <p className="text-sm text-slate-500 dark:text-slate-400">Compará dos snapshots capturados de una misma conexión.</p>
      <section className="card mt-6 grid gap-4 md:grid-cols-3">
        <label className="block text-sm">
          Conexión
          <select
            className="input mt-1"
            value={connectionId}
            onChange={(event) => {
              setConnectionId(event.target.value);
              setBefore('');
              setAfter('');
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
          Snapshot anterior
          <select className="input mt-1" value={before} onChange={(event) => setBefore(event.target.value)}>
            <option value="">Seleccionar…</option>
            {options.map((item) => (
              <option key={item.id} value={item.id}>
                {item.captured_at.slice(0, 19)}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-sm">
          Snapshot actual
          <select className="input mt-1" value={after} onChange={(event) => setAfter(event.target.value)}>
            <option value="">Seleccionar…</option>
            {options.map((item) => (
              <option key={item.id} value={item.id}>
                {item.captured_at.slice(0, 19)}
              </option>
            ))}
          </select>
        </label>
      </section>

      {before === after && before && <p className="mt-4 text-sm text-amber-600">Elegí dos snapshots distintos.</p>}
      {diff.data && (
        <section className="card mt-6">
          <h2 className="font-semibold">Cambios ({diff.data.length})</h2>
          {diff.data.length === 0 && <p className="mt-2 text-sm">No hay diferencias estructurales.</p>}
          <table className="mt-3 w-full text-sm">
            <thead>
              <tr className="text-left text-slate-500">
                <th className="py-2">Tipo</th>
                <th>Objeto</th>
                <th>Detalle</th>
              </tr>
            </thead>
            <tbody>
              {diff.data.map((change, index) => (
                <tr className="border-t border-slate-200 dark:border-slate-800" key={`${change.object_ref}-${index}`}>
                  <td className="py-2">{change.change_type} · {change.object_type}</td>
                  <td>{change.object_ref}</td>
                  <td>{change.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </Layout>
  );
}
