import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { DocsPage } from '@/features/docs/DocumentationPortalPage';
import { ThemeProvider } from '@/app/providers/ThemeProvider';

function renderDocsPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <BrowserRouter>
          <DocsPage />
        </BrowserRouter>
      </ThemeProvider>
    </QueryClientProvider>
  );
}

describe('DocsPage (/docs)', () => {
  it('renders technical & clinical documentation sections and risk reduction table', () => {
    renderDocsPage();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      /PredictRx-AI Technical & Clinical Documentation/i
    );
    const goldenLink = screen.getByText(/GOLDEN_01 — CKD Stage 3a \+ Ketorolac/i).closest('a');
    expect(goldenLink).toHaveAttribute('href', '/analyze?scenario=GOLDEN_01_CKD_KETOROLAC');
    expect(screen.getAllByText(/-42\.2 pp/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/1\. Allergy & Cross-Reactivity Guard/i)).toBeInTheDocument();
    expect(screen.getByText(/Clinical Knowledge Graph & 8-Stage Pipeline/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Swagger UI/i).length).toBeGreaterThan(0);
  });

  it('filters REST API contract endpoints dynamically', () => {
    renderDocsPage();
    const searchInput = screen.getByPlaceholderText(/Filter endpoints/i);
    fireEvent.change(searchInput, { target: { value: 'pdf' } });
    expect(screen.getByText(/\/api\/v1\/reports\/\{id\}\/pdf/i)).toBeInTheDocument();
    expect(screen.queryByText(/\/api\/v1\/auth\/register/i)).not.toBeInTheDocument();
  });
});
