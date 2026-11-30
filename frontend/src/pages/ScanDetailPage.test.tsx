import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { HttpResponse, http } from 'msw';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnalyzerStatus, Finding, Report, Scan } from '@/api/types';
import { useAuthStore } from '@/store/auth';
import { server } from '@/test/setup';
import { ScanDetailPage } from './ScanDetailPage';

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  readonly url: string;
  onmessage: ((event: MessageEvent<string>) => void) | null = null;
  close = vi.fn();

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }
}

const scan: Scan = {
  id: 'scan-1',
  connection_id: 'conn-1',
  snapshot_id: 'snap-1',
  status: 'done',
  stage: 'done',
  progress: 100,
  score: 87,
  error: null,
  started_at: '2026-01-02T10:00:00Z',
  finished_at: '2026-01-02T10:30:00Z',
};

const findings: Finding[] = [
  {
    id: 'finding-1',
    rule_id: 'IDX001',
    category: 'indexes',
    severity: 'high',
    object_ref: 'public.orders',
    title: 'Índice faltante en orders',
    description: 'Falta un índice en customer_id.',
    evidence: {},
    recommendation: 'Crear el índice sugerido.',
    suggested_sql: 'CREATE INDEX ...',
    status: 'open',
    created_at: '2026-01-02T10:20:00Z',
  },
  {
    id: 'finding-2',
    rule_id: 'DQ001',
    category: 'quality',
    severity: 'low',
    object_ref: 'public.users',
    title: 'Columna sin descripción',
    description: 'La columna email no tiene comentario.',
    evidence: {},
    recommendation: 'Documentar la columna.',
    suggested_sql: null,
    status: 'open',
    created_at: '2026-01-02T10:21:00Z',
  },
];

const analyzerStatuses: AnalyzerStatus[] = [
  {
    id: 'status-1',
    scan_id: 'scan-1',
    rule_id: 'PERF001',
    category: 'performance',
    analyzer: 'SlowQueryAnalyzer',
    reason: 'pg_stat_statements_unavailable',
    status: 'not_analyzed',
    created_at: '2026-01-02T10:29:00Z',
  },
];

const reports: Report[] = [
  {
    id: 'report-1',
    scan_id: 'scan-1',
    format: 'pdf',
    created_at: '2026-01-02T10:30:00Z',
  },
];

describe('ScanDetailPage', () => {
  beforeEach(() => {
    localStorage.setItem('sentinel_token', 'token-1');
    useAuthStore.setState({ token: 'token-1', orgId: 'org-1', email: 'admin@example.com', role: 'admin' });
    FakeWebSocket.instances = [];
    vi.stubGlobal('WebSocket', FakeWebSocket);
  });

  it('renders a completed scan, findings and reports using the real API client', async () => {
    server.use(
      http.get('*/api/v1/scans/scan-1', () => HttpResponse.json(scan)),
      http.get('*/api/v1/scans/scan-1/findings', () => HttpResponse.json(findings)),
      http.get('*/api/v1/scans/scan-1/analyzer-status', () => HttpResponse.json(analyzerStatuses)),
      http.get('*/api/v1/scans/scan-1/reports', () => HttpResponse.json(reports)),
    );

    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={['/scans/scan-1']}>
          <Routes>
            <Route path="/scans/:id" element={<ScanDetailPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText('Estado: done')).toBeInTheDocument();
    expect(screen.getByText('Etapa: done')).toBeInTheDocument();
    expect(screen.getByText('87')).toBeInTheDocument();
    expect(await screen.findByText('Hallazgos (2)')).toBeInTheDocument();
    expect(screen.getByText('Índice faltante en orders')).toBeInTheDocument();
    expect(screen.getByText('Columna sin descripción')).toBeInTheDocument();
    expect(await screen.findByText('PERF001 — No analizado: pg_stat_statements_unavailable')).toBeInTheDocument();
    expect(await screen.findByText(/PDF · 2026-01-02T10:30/)).toBeInTheDocument();

    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(FakeWebSocket.instances[0].url).toContain('/api/v1/ws/scans/scan-1/progress?token=token-1');
  });
});
