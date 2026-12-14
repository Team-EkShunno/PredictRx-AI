import React, { createContext, useContext, useEffect, useState } from 'react';

type Theme = 'dark' | 'light' | 'system';

interface ThemeProviderProps {
  children: React.ReactNode;
  defaultTheme?: Theme;
  storageKey?: string;
}

interface ThemeProviderState {
  theme: Theme;
  setTheme: (theme: Theme) => void;
  isDark: boolean;
}

const initialState: ThemeProviderState = {
  theme: 'dark',
  setTheme: () => null,
  isDark: true,
};

const ThemeProviderContext = createContext<ThemeProviderState>(initialState);

function resolveEffectiveTheme(theme: Theme): 'dark' | 'light' {
  if (theme === 'system') {
    if (typeof window !== 'undefined' && window.matchMedia) {
      return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
    return 'dark';
  }
  return theme;
}

export function ThemeProvider({
  children,
  defaultTheme = 'dark',
  storageKey = 'predictrx-ui-theme',
  ...props
}: ThemeProviderProps) {
  const [theme, setTheme] = useState<Theme>(() => {
    let initial: Theme = defaultTheme;
    try {
      const saved = localStorage.getItem(storageKey) as Theme | null;
      if (saved === 'dark' || saved === 'light' || saved === 'system') {
        initial = saved;
      }
    } catch {
      initial = defaultTheme;
    }
    if (typeof window !== 'undefined' && window.document?.documentElement) {
      const root = window.document.documentElement;
      root.classList.remove('light', 'dark');
      root.classList.add(resolveEffectiveTheme(initial));
    }
    return initial;
  });

  const [isDark, setIsDark] = useState<boolean>(() => resolveEffectiveTheme(theme) === 'dark');

  useEffect(() => {
    const root = window.document.documentElement;
    root.classList.remove('light', 'dark');
    const effectiveTheme = resolveEffectiveTheme(theme);
    root.classList.add(effectiveTheme);
    setIsDark(effectiveTheme === 'dark');
  }, [theme]);

  const value = {
    theme,
    isDark,
    setTheme: (newTheme: Theme) => {
      try {
        localStorage.setItem(storageKey, newTheme);
      } catch {
        // Safe fallback if local storage disabled
      }
      setTheme(newTheme);
    },
  };

  return (
    <ThemeProviderContext.Provider {...props} value={value}>
      {children}
    </ThemeProviderContext.Provider>
  );
}

export const useTheme = () => {
  const context = useContext(ThemeProviderContext);
  if (context === undefined) throw new Error('useTheme must be used within a ThemeProvider');
  return context;
};
