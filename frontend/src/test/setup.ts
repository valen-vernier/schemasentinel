import '@testing-library/jest-dom/vitest';
import { afterAll, afterEach, beforeAll, vi } from 'vitest';
import { setupServer } from 'msw/node';
import { useAuthStore } from '@/store/auth';

export const server = setupServer();

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' });
});

afterEach(() => {
  server.resetHandlers();
  useAuthStore.setState({ token: null, orgId: null, email: null, role: null });
  localStorage.clear();
  vi.unstubAllGlobals();
});

afterAll(() => {
  server.close();
});
