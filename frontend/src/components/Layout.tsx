import { useEffect, type ReactNode } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { useAuthStore } from '@/store/auth';
import { useThemeStore } from '@/store/theme';

const links = [
  { to: '/', label: 'Panel' },
  { to: '/connections', label: 'Conexiones' },
  { to: '/diff', label: 'Comparación' },
  { to: '/rules', label: 'Reglas' },
  { to: '/reports', label: 'Informes' },
];

export function Layout({ children }: { children: ReactNode }) {
  const { email, role, clear } = useAuthStore();
  const { theme, toggle } = useThemeStore();
  const navigate = useNavigate();

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }, [theme]);

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3">
          <NavLink to="/" className="text-lg font-semibold text-indigo-600 dark:text-indigo-400">
            SchemaSentinel
          </NavLink>
          <nav className="flex flex-wrap gap-1">
            {links.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                end={link.to === '/'}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-2 text-sm ${
                    isActive
                      ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-200'
                      : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                  }`
                }
              >
                {link.label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-3 text-sm">
            <button className="button-secondary" onClick={toggle} type="button">
              {theme === 'light' ? 'Oscuro' : 'Claro'}
            </button>
            <span className="hidden text-slate-500 sm:inline dark:text-slate-400">{email} · {role}</span>
            <button
              className="button-secondary"
              onClick={() => {
                clear();
                navigate('/login');
              }}
              type="button"
            >
              Salir
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-6 py-8">{children}</main>
    </div>
  );
}
