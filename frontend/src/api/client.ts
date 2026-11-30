import type {
  AnalyzerStatus,
  Connection,
  ConnectionInput,
  ConnectionTest,
  Finding,
  MeResponse,
  QualityRule,
  Report,
  Scan,
  SchemaChange,
  Snapshot,
  TokenPair,
  TrendPoint,
  User,
} from './types';

const API_BASE = '/api/v1';

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function token(): string | null {
  return localStorage.getItem('sentinel_token');
}

function describeError(payload: unknown, status: number): string {
  if (typeof payload === 'object' && payload !== null) {
    const record = payload as Record<string, unknown>;
    if (typeof record.detail === 'string') return record.detail;
    if (typeof record.title === 'string') return record.title;
  }
  return `Error ${status}`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const auth = token();
  if (auth) headers.set('Authorization', `Bearer ${auth}`);
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    const record = typeof payload === 'object' && payload !== null ? (payload as Record<string, unknown>) : {};
    throw new ApiError(response.status, String(record.code ?? 'request_failed'), describeError(payload, response.status));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function jsonInit(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  };
}

export const api = {
  register(payload: { email: string; password: string; full_name: string; organization_name: string }) {
    return request<User>('/auth/register', jsonInit('POST', payload));
  },
  login(email: string, password: string) {
    return request<TokenPair>('/auth/login', jsonInit('POST', { email, password }));
  },
  me() {
    return request<MeResponse>('/auth/me');
  },
  connections(orgId: string) {
    return request<Connection[]>(`/organizations/${orgId}/connections`);
  },
  createConnection(orgId: string, payload: ConnectionInput) {
    return request<Connection>(`/organizations/${orgId}/connections`, jsonInit('POST', payload));
  },
  testConnection(connectionId: string) {
    return request<ConnectionTest>(`/connections/${connectionId}/test`, { method: 'POST' });
  },
  snapshot(connectionId: string) {
    return request<Snapshot>(`/connections/${connectionId}/snapshot`, { method: 'POST' });
  },
  enqueueScan(connectionId: string) {
    return request<Scan>(`/connections/${connectionId}/scans`, { method: 'POST' });
  },
  snapshots(connectionId: string) {
    return request<Snapshot[]>(`/connections/${connectionId}/snapshots`);
  },
  trends(connectionId: string) {
    return request<TrendPoint[]>(`/connections/${connectionId}/trends`);
  },
  scan(scanId: string) {
    return request<Scan>(`/scans/${scanId}`);
  },
  findings(scanId: string) {
    return request<Finding[]>(`/scans/${scanId}/findings`);
  },
  analyzerStatus(scanId: string) {
    return request<AnalyzerStatus[]>(`/scans/${scanId}/analyzer-status`);
  },
  diff(snapshotId: string, againstSnapshotId: string) {
    return request<SchemaChange[]>(`/snapshots/${snapshotId}/diff?against_snapshot_id=${againstSnapshotId}`);
  },
  qualityRules(orgId: string) {
    return request<QualityRule[]>(`/organizations/${orgId}/quality-rules`);
  },
  importQualityRules(orgId: string, yaml: string, connectionId: string | null) {
    return request<QualityRule[]>(`/organizations/${orgId}/quality-rules`, jsonInit('POST', { yaml, connection_id: connectionId }));
  },
  reports(scanId: string) {
    return request<Report[]>(`/scans/${scanId}/reports`);
  },
  createReport(scanId: string, format: 'html' | 'pdf' | 'xlsx') {
    return request<Report>(`/scans/${scanId}/reports`, jsonInit('POST', { format }));
  },
  async downloadReport(reportId: string): Promise<Blob> {
    const auth = token();
    const headers = new Headers();
    if (auth) headers.set('Authorization', `Bearer ${auth}`);
    const response = await fetch(`${API_BASE}/reports/${reportId}/download`, { headers });
    if (!response.ok) throw new ApiError(response.status, 'download_failed', 'No se pudo descargar el informe.');
    return response.blob();
  },
};

export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
