import { lazy, Suspense, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError } from '@/api/client';
import { Layout } from '@/components/Layout';
import { useAuthStore } from '@/store/auth';
import { useThemeStore } from '@/store/theme';

const Editor = lazy(() => import('@monaco-editor/react'));

const example = `rules:
  - name: Nulos de email
    object_ref: public.customers
    rule_kind: null_ratio
    column: email
    max_null_ratio: 0.1
`;

export function RulesPage() {
  const orgId = useAuthStore((state) => state.orgId);
  const theme = useThemeStore((state) => state.theme);
  const queryClient = useQueryClient();
  const [yaml, setYaml] = useState(example);
  const [connectionId, setConnectionId] = useState('');
  const rules = useQuery({
    queryKey: ['quality-rules', orgId],
    queryFn: () => api.qualityRules(orgId ?? ''),
    enabled: Boolean(orgId),
  });
  const connections = useQuery({
    queryKey: ['connections', orgId],
    queryFn: () => api.connections(orgId ?? ''),
    enabled: Boolean(orgId),
  });
  const importMutation = useMutation({
    mutationFn: () => api.importQualityRules(orgId ?? '', yaml, connectionId || null),
    onSuccess: async () => queryClient.invalidateQueries({ queryKey: ['quality-rules', orgId] }),
  });

  return (
    <Layout>
      <h1 className="text-2xl font-semibold">Reglas de calidad</h1>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="card">
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-semibold">Editor YAML</h2>
            <select className="input w-auto" value={connectionId} onChange={(event) => setConnectionId(event.target.value)}>
              <option value="">Todas las conexiones</option>
              {connections.data?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
          <div className="mt-3 overflow-hidden rounded-lg border border-slate-200 dark:border-slate-800">
            <Suspense fallback={<div className="h-[360px] p-4 text-sm text-slate-500">Cargando editor…</div>}>
              <Editor
                height="360px"
                defaultLanguage="yaml"
                language="yaml"
                theme={theme === 'dark' ? 'vs-dark' : 'light'}
                value={yaml}
                onChange={(value) => setYaml(value ?? '')}
              />
            </Suspense>
          </div>
          {importMutation.error && (
            <p className="mt-2 text-sm text-red-600">
              {importMutation.error instanceof ApiError ? importMutation.error.message : String(importMutation.error)}
            </p>
          )}
          <button className="button mt-3" onClick={() => importMutation.mutate()} type="button">
            Importar reglas
          </button>
        </section>
        <section className="card">
          <h2 className="font-semibold">Reglas activas ({rules.data?.length ?? 0})</h2>
          <ul className="mt-3 space-y-2">
            {rules.data?.map((rule) => (
              <li className="border-b border-slate-200 pb-2 text-sm last:border-0 dark:border-slate-800" key={rule.id}>
                <p className="font-medium">{rule.name}</p>
                <p className="text-slate-500">
                  {rule.rule_kind} · {rule.object_ref}
                </p>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </Layout>
  );
}
