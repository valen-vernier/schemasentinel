export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Membership {
  role: string;
  organization: Organization;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  white_label: Record<string, unknown>;
  created_at: string;
}

export interface MeResponse {
  user: User;
  memberships: Membership[];
}

export interface Connection {
  id: string;
  name: string;
  engine: 'postgres' | 'mysql';
  host: string;
  port: number;
  database_name: string;
  username: string;
  ssl_mode: string;
  is_active: boolean;
  last_tested_at: string | null;
  created_at: string;
}

export interface ConnectionInput {
  name: string;
  engine: 'postgres' | 'mysql';
  host: string;
  port: number;
  database_name: string;
  username: string;
  password: string;
  ssl_mode: string;
}

export interface ConnectionTest {
  ok: boolean;
  message: string;
  server_version: string;
  role: string;
  read_only: boolean;
}

export interface Snapshot {
  id: string;
  connection_id: string;
  captured_at: string;
}

export interface AnalyzerStatus {
  id: string;
  scan_id: string;
  rule_id: string;
  category: string;
  analyzer: string;
  reason: string;
  status: string;
  created_at: string;
}

export interface Scan {
  id: string;
  connection_id: string;
  snapshot_id: string | null;
  status: string;
  stage: string;
  progress: number;
  score: number | null;
  error: Record<string, unknown> | null;
  started_at: string;
  finished_at: string | null;
}

export interface ScanProgress {
  scan_id: string;
  status: string;
  stage: string;
  progress: number;
  score: number | null;
  message: string;
}

export interface Finding {
  id: string;
  rule_id: string;
  category: string;
  severity: 'critical' | 'high' | 'medium' | 'low';
  object_ref: string;
  title: string;
  description: string;
  evidence: Record<string, unknown>;
  recommendation: string;
  suggested_sql: string | null;
  status: string;
  created_at: string;
}

export interface TrendPoint {
  scan_id: string;
  started_at: string;
  finished_at: string | null;
  score: number | null;
  finding_count: number;
}

export interface SchemaChange {
  change_type: string;
  object_type: string;
  object_ref: string;
  detail: string;
}

export interface QualityRule {
  id: string;
  connection_id: string | null;
  name: string;
  object_ref: string;
  rule_kind: string;
  config: Record<string, unknown>;
  enabled: boolean;
}

export interface Report {
  id: string;
  scan_id: string;
  format: 'html' | 'pdf' | 'xlsx';
  created_at: string;
}
