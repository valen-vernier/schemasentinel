import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { HttpResponse, http } from 'msw';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it } from 'vitest';
import type { Connection, ConnectionInput } from '@/api/types';
import { useAuthStore } from '@/store/auth';
import { server } from '@/test/setup';
import { ConnectionsPage } from './ConnectionsPage';

const existing: Connection = {
  id: 'conn-1',
  name: 'Producción',
  engine: 'postgres',
  host: 'db.local',
  port: 5432,
  database_name: 'app',
  username: 'reader',
  ssl_mode: 'require',
  is_active: true,
  last_tested_at: null,
  created_at: '2026-01-01T00:00:00Z',
};

const newConnection: ConnectionInput = {
  name: 'Analytics DB',
  engine: 'mysql',
  host: 'db.internal',
  port: 3306,
  database_name: 'analytics',
  username: 'reader',
  password: 'super-secret',
  ssl_mode: 'require',
};

describe('ConnectionsPage', () => {
  beforeEach(() => {
    localStorage.setItem('sentinel_token', 'token-1');
    localStorage.setItem('sentinel_org', 'org-1');
    useAuthStore.setState({ token: 'token-1', orgId: 'org-1', email: 'admin@example.com', role: 'admin' });
  });

  it('renders connections and creates one through the real API client', async () => {
    const stored: Connection[] = [existing];
    let createBody: unknown;
    let createAuthorization: string | null = null;

    server.use(
      http.get('*/api/v1/organizations/org-1/connections', () => HttpResponse.json(stored)),
      http.post('*/api/v1/organizations/org-1/connections', async ({ request }) => {
        createBody = await request.json();
        createAuthorization = request.headers.get('Authorization');
        const payload = createBody as ConnectionInput;
        const created: Connection = {
          ...payload,
          id: 'conn-2',
          is_active: true,
          last_tested_at: null,
          created_at: '2026-01-02T00:00:00Z',
        };
        stored.push(created);
        return HttpResponse.json(created, { status: 201 });
      }),
    );

    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={['/connections']}>
          <ConnectionsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByRole('heading', { name: existing.name })).toBeInTheDocument();
    expect(screen.getByText('postgres · db.local:5432/app')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Nombre/), { target: { value: newConnection.name } });
    fireEvent.change(screen.getByLabelText(/Motor/), { target: { value: 'mysql' } });
    fireEvent.change(screen.getByLabelText(/Puerto/), { target: { value: String(newConnection.port) } });
    fireEvent.change(screen.getByLabelText(/Host/), { target: { value: newConnection.host } });
    fireEvent.change(screen.getByLabelText(/Base de datos/), { target: { value: newConnection.database_name } });
    fireEvent.change(screen.getByLabelText(/Usuario/), { target: { value: newConnection.username } });
    fireEvent.change(screen.getByLabelText(/Contraseña/), { target: { value: newConnection.password } });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar conexión' }));

    expect(await screen.findByText('Conexión creada.')).toBeInTheDocument();
    expect(createBody).toEqual(newConnection);
    expect(createAuthorization).toBe('Bearer token-1');
    expect(await screen.findByRole('heading', { name: newConnection.name })).toBeInTheDocument();
    expect(screen.getByText('mysql · db.internal:3306/analytics')).toBeInTheDocument();
  });
});
