import { apiClient, ENABLE_MOCK_FALLBACK, MOCK_LATENCY_MS } from './apiClient';
import { DrugInteraction } from '../types';
import { COMMON_DRUG_INTERACTIONS } from '../constants';

export async function getDrugInteractions(search?: string, severity?: string): Promise<DrugInteraction[]> {
  try {
    const response = await apiClient.get<DrugInteraction[]>('/api/v1/drug-interactions', {
      params: { search, severity },
    });
    return response.data;
  } catch (error) {
    if (ENABLE_MOCK_FALLBACK) {
      await new Promise((r) => setTimeout(r, MOCK_LATENCY_MS));
      let results = [...COMMON_DRUG_INTERACTIONS];
      if (search && search.trim()) {
        const q = search.toLowerCase();
        results = results.filter(
          (i) =>
            i.drug_a.toLowerCase().includes(q) ||
            i.drug_b.toLowerCase().includes(q) ||
            i.mechanism?.toLowerCase().includes(q) ||
            i.clinical_significance.toLowerCase().includes(q)
        );
      }
      if (severity && severity !== 'ALL') {
        results = results.filter((i) => i.severity === severity);
      }
      return results;
    }
    throw error;
  }
}

export async function checkInteractionsDirect(drugs: string[]): Promise<DrugInteraction[]> {
  try {
    const response = await apiClient.post<DrugInteraction[]>('/api/v1/drug-interactions/check', {
      drugs,
    });
    return response.data;
  } catch (error) {
    if (ENABLE_MOCK_FALLBACK) {
      const lower = drugs.map((d) => d.trim().toLowerCase()).filter(Boolean);
      return COMMON_DRUG_INTERACTIONS.filter((i) => {
        const da = i.drug_a.toLowerCase();
        const db = i.drug_b.toLowerCase();
        const hasA = lower.some((d) => da.includes(d) || d.includes(da));
        const hasB = lower.some((d) => db.includes(d) || d.includes(db));
        return lower.length >= 2 ? hasA && hasB : hasA || hasB;
      });
    }
    throw error;
  }
}
