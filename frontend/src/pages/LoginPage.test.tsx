import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { HttpResponse, http } from 'msw';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { useAuthStore } from '@/store/auth';
import { server } from '@/test/setup';
import { LoginPage } from './LoginPage';

const email = 'admin@example.com';
const password = 's3cret';

const profile = {
  user: {
    id: 'user-1',
    email,
    full_name: 'Admin',
    is_active: true,
    created_at: '2026-01-01T00:00:00Z',
  },
  memberships: [
    {
      role: 'admin',
      organization: {
        id: 'org-1',
        name: 'Demo',
        slug: 'demo',
        white_label: {},
        created_at: '2026-01-01T00:00:00Z',
      },
    },
  ],
};

describe('LoginPage', () => {
  it('logs in through the real API client and navigates to the dashboard', async () => {
    let loginBody: unknown;
    let meAuthorization: string | null = null;

    server.use(
      http.post('*/api/v1/auth/login', async ({ request }) => {
        loginBody = await request.json();
        return HttpResponse.json({
          access_token: 'access-token',
          refresh_token: 'refresh-token',
          token_type: 'bearer',
          expires_in: 3600,
        });
      }),
      http.get('*/api/v1/auth/me', ({ request }) => {
        meAuthorization = request.headers.get('Authorization');
        return HttpResponse.json(profile);
      }),
    );

    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
        <MemoryRouter initialEntries={['/login']}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<p>Dashboard route</p>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    fireEvent.change(screen.getByLabelText(/Correo electrónico/), { target: { value: email } });
    fireEvent.change(screen.getByLabelText(/Contraseña/), { target: { value: password } });
    fireEvent.click(screen.getByRole('button', { name: 'Ingresar' }));

    expect(await screen.findByText('Dashboard route')).toBeInTheDocument();
    expect(loginBody).toEqual({ email, password });
    expect(meAuthorization).toBe('Bearer access-token');
    expect(localStorage.getItem('sentinel_token')).toBe('access-token');
    expect(localStorage.getItem('sentinel_org')).toBe('org-1');
    expect(localStorage.getItem('sentinel_email')).toBe(email);
    expect(localStorage.getItem('sentinel_role')).toBe('admin');
    expect(useAuthStore.getState()).toMatchObject({
      token: 'access-token',
      orgId: 'org-1',
      email,
      role: 'admin',
    });
  });
});
