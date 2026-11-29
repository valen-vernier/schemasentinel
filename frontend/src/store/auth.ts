import { create } from 'zustand';

interface AuthState {
  token: string | null;
  orgId: string | null;
  email: string | null;
  role: string | null;
  setSession: (token: string, orgId: string, email: string, role: string) => void;
  clear: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  token: localStorage.getItem('sentinel_token'),
  orgId: localStorage.getItem('sentinel_org'),
  email: localStorage.getItem('sentinel_email'),
  role: localStorage.getItem('sentinel_role'),
  setSession: (accessToken, orgId, email, role) => {
    localStorage.setItem('sentinel_token', accessToken);
    localStorage.setItem('sentinel_org', orgId);
    localStorage.setItem('sentinel_email', email);
    localStorage.setItem('sentinel_role', role);
    set({ token: accessToken, orgId, email, role });
  },
  clear: () => {
    localStorage.removeItem('sentinel_token');
    localStorage.removeItem('sentinel_org');
    localStorage.removeItem('sentinel_email');
    localStorage.removeItem('sentinel_role');
    set({ token: null, orgId: null, email: null, role: null });
  },
}));
