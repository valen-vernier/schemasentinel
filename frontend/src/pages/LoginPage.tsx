import { useState, type FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Navigate, useNavigate } from 'react-router-dom';
import { api, ApiError } from '@/api/client';
import { useAuthStore } from '@/store/auth';

export function LoginPage() {
  const token = useAuthStore((state) => state.token);
  const setSession = useAuthStore((state) => state.setSession);
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const mutation = useMutation({
    mutationFn: async () => {
      const tokens = await api.login(email, password);
      localStorage.setItem('sentinel_token', tokens.access_token);
      const profile = await api.me();
      const membership = profile.memberships[0];
      if (!membership) throw new Error('El usuario no pertenece a ninguna organización.');
      setSession(tokens.access_token, membership.organization.id, email, membership.role);
      return profile;
    },
    onSuccess: () => navigate('/'),
  });

  if (token) return <Navigate to="/" replace />;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <form className="card w-full max-w-md space-y-4" onSubmit={submit}>
        <div>
          <h1 className="text-3xl font-semibold text-indigo-600 dark:text-indigo-400">SchemaSentinel</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Ingresá para auditar tus bases de datos.</p>
        </div>
        <label className="block text-sm">
          Correo electrónico
          <input
            className="input mt-1"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />
        </label>
        <label className="block text-sm">
          Contraseña
          <input
            className="input mt-1"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </label>
        {mutation.error && (
          <p className="text-sm text-red-600">
            {mutation.error instanceof ApiError || mutation.error instanceof Error
              ? mutation.error.message
              : 'No se pudo iniciar sesión.'}
          </p>
        )}
        <button className="button w-full" disabled={mutation.isPending} type="submit">
          {mutation.isPending ? 'Ingresando…' : 'Ingresar'}
        </button>
      </form>
    </main>
  );
}
