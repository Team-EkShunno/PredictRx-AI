import React from 'react';
import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthPage } from '@/features/auth/AuthPage';
import { extractAuthErrorMessage } from '@/services/authService';

describe('Auth registration validation & 422 error parsing', () => {
  it('extracts readable localized messages from FastAPI 422 detail arrays', () => {
    const err422 = {
      response: {
        status: 422,
        data: {
          detail: [
            {
              loc: ['body', 'password'],
              msg: 'String should have at least 8 characters',
            },
          ],
        },
      },
      message: 'Request failed with status code 422',
    };

    expect(extractAuthErrorMessage(err422, false)).toBe(
      'Password must be at least 8 characters long.'
    );
    expect(extractAuthErrorMessage(err422, true)).toBe(
      'পাসওয়ার্ড কমপক্ষে ৮ অক্ষরের হতে হবে।'
    );

    const errCustom = {
      response: {
        status: 422,
        data: {
          error: {
            details: [{ field: 'email', message: 'Invalid email format' }],
          },
        },
      },
    };
    expect(extractAuthErrorMessage(errCustom, false)).toBe('Invalid email format');
  });

  it('displays live password requirement hint in register mode', () => {
    render(
      <MemoryRouter>
        <AuthPage />
      </MemoryRouter>
    );

    // Switch to Register tab
    const registerTab = screen.getByRole('tab', { name: /Register/i });
    fireEvent.mouseDown(registerTab);
    fireEvent.click(registerTab);

    expect(screen.getByText('Min. 8 chars')).toBeInTheDocument();

    const pwInput = screen.getByPlaceholderText('Minimum 8 characters');
    fireEvent.change(pwInput, { target: { value: 'Secret12' } });

    expect(screen.getByText('✓ 8+ chars')).toBeInTheDocument();
  });
});
