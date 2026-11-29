import { create } from 'zustand';

type Theme = 'light' | 'dark';

interface ThemeState {
  theme: Theme;
  toggle: () => void;
}

const initial = (localStorage.getItem('sentinel_theme') as Theme | null) ?? 'light';

export const useThemeStore = create<ThemeState>((set) => ({
  theme: initial,
  toggle: () =>
    set((state) => {
      const theme: Theme = state.theme === 'light' ? 'dark' : 'light';
      localStorage.setItem('sentinel_theme', theme);
      document.documentElement.classList.toggle('dark', theme === 'dark');
      return { theme };
    }),
}));
