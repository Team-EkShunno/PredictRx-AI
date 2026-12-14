import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { ThemeProvider, useTheme } from '@/app/providers/ThemeProvider';
import { DEFAULT_LANGUAGE, getInitialLanguage, STORAGE_KEY } from '@/i18n';

function ThemeProbe() {
  const { theme, isDark, setTheme } = useTheme();
  return (
    <div>
      <span data-testid="theme-val">{theme}</span>
      <span data-testid="is-dark">{String(isDark)}</span>
      <button type="button" onClick={() => setTheme('light')}>
        Switch to Light
      </button>
    </div>
  );
}

describe('First-Time User Defaults (Bangla + Dark Mode)', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove('light', 'dark');
  });

  it('defaults to Bangla (bn) when no language is saved in localStorage', () => {
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
    expect(DEFAULT_LANGUAGE).toBe('bn');
    expect(getInitialLanguage()).toBe('bn');
  });

  it('defaults to Dark Mode when no theme is saved in localStorage and persists manual toggles', () => {
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>
    );

    expect(screen.getByTestId('theme-val')).toHaveTextContent('dark');
    expect(screen.getByTestId('is-dark')).toHaveTextContent('true');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(document.documentElement.classList.contains('light')).toBe(false);

    // Manual toggle to light persists and updates DOM
    fireEvent.click(screen.getByRole('button', { name: /Switch to Light/i }));
    expect(screen.getByTestId('theme-val')).toHaveTextContent('light');
    expect(screen.getByTestId('is-dark')).toHaveTextContent('false');
    expect(localStorage.getItem('predictrx-ui-theme')).toBe('light');
    expect(document.documentElement.classList.contains('light')).toBe(true);
  });
});
