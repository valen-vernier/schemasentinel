import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api, ApiError } from '@/api/client';
import type { ConnectionInput } from '@/api/types';
import { Layout } from '@/components/Layout';
import { useAuthStore } from '@/store/auth';

const emptyForm: ConnectionInput = {
  name: '',
  engine: 'postgres',
  host: '127.0.0.1',
  port: 5432,
  database_name: '',
  username: '',
  password: '',
  ssl_mode: 'require',
};

export function ConnectionsPage() {
  const orgId = useAuthStore((state) => state.orgId);
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [form, setForm] = useState<ConnectionInput>(emptyForm);
  const [status, setStatus] = useState('');
  const connections = useQuery({
    queryKey: ['connections', orgId],
    queryFn: () => api.connections(orgId ?? ''),
    enabled: Boolean(orgId),
  });

  const create = useMutation({
    mutationFn: () => api.createConnection(orgId ?? '', form),
    onSuccess: async () => {
      setForm(emptyForm);
      setStatus('Conexión creada.');
      await queryClient.invalidateQueries({ queryKey: ['connections', orgId] });
    },
  });
  const test = useMutation({
    mutationFn: (id: string) => api.testConnection(id),
    onSuccess: (result) => setStatus(result.message),
  });
  const scan = useMutation({
    mutationFn: (id: string) => api.enqueueScan(id),
    onSuccess: (result) => navigate(`/scans/${result.id}`),
  });
  const snapshot = useMutation({
    mutationFn: (id: string) => api.snapshot(id),
    onSuccess: () => setStatus('Snapshot capturado.'),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate();
  };
  const error = create.error ?? test.error ?? scan.error ?? snapshot.error;

  return (
    <Layout>
      <h1 className="text-2xl font-semibold">Conexiones</h1>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <form className="card space-y-3" onSubmit={submit}>
          <h2 className="font-semibold">Nueva conexión de solo lectura</h2>
          <label className="block text-sm">
            Nombre
            <input className="input mt-1" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="block text-sm">
              Motor
              <select
                className="input mt-1"
                value={form.engine}
                onChange={(event) =>
                  setForm({ ...form, engine: event.target.value === 'mysql' ? 'mysql' : 'postgres' })
                }
              >
                <option value="postgres">PostgreSQL</option>
                <option value="mysql">MySQL</option>
              </select>
            </label>
            <label className="block text-sm">
              Puerto
              <input
                className="input mt-1"
                type="number"
                value={form.port}
                onChange={(event) => setForm({ ...form, port: Number(event.target.value) })}
                required
              />
            </label>
          </div>
          <label className="block text-sm">
            Host
            <input className="input mt-1" value={form.host} onChange={(event) => setForm({ ...form, host: event.target.value })} required />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="block text-sm">
              Base de datos
              <input
                className="input mt-1"
                value={form.database_name}
                onChange={(event) => setForm({ ...form, database_name: event.target.value })}
                required
              />
            </label>
            <label className="block text-sm">
              Usuario
              <input className="input mt-1" value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} required />
            </label>
          </div>
          <label className="block text-sm">
            Contraseña
            <input
              className="input mt-1"
              type="password"
              value={form.password}
              onChange={(event) => setForm({ ...form, password: event.target.value })}
              required
            />
          </label>
          <button className="button" disabled={create.isPending} type="submit">
            Guardar conexión
          </button>
        </form>

        <section className="space-y-3">
          {status && <p className="card text-sm text-emerald-700 dark:text-emerald-300">{status}</p>}
          {error && <p className="card text-sm text-red-600">{error instanceof ApiError ? error.message : String(error)}</p>}
          {connections.data?.map((connection) => (
            <article className="card" key={connection.id}>
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h2 className="font-semibold">{connection.name}</h2>
                  <p className="text-sm text-slate-500">
                    {connection.engine} · {connection.host}:{connection.port}/{connection.database_name}
                  </p>
                </div>
                <span className="text-xs uppercase tracking-wide text-slate-400">
                  {connection.is_active ? 'activa' : 'inactiva'}
                </span>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <button className="button-secondary" onClick={() => test.mutate(connection.id)} type="button">
                  Probar
                </button>
                <button className="button-secondary" onClick={() => snapshot.mutate(connection.id)} type="button">
                  Capturar snapshot
                </button>
                <button className="button" onClick={() => scan.mutate(connection.id)} type="button">
                  Auditar
                </button>
              </div>
            </article>
          ))}
        </section>
      </div>
    </Layout>
  );
}
