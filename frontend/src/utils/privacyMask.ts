/**
 * Client-side PII Anonymization & De-identification Helpers
 * Default: OFF (false) so existing clinical workflows remain unchanged unless explicitly enabled.
 */

export const PRIVACY_MODE_STORAGE_KEY = 'predictrx_privacy_mode';

function shortHash4(seed: string): string {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0).toString(16).toUpperCase().padStart(4, '0').slice(0, 4);
}

export function getPrivacyMode(): boolean {
  try {
    return localStorage.getItem(PRIVACY_MODE_STORAGE_KEY) === 'true';
  } catch {
    return false;
  }
}

export function setPrivacyMode(enabled: boolean): void {
  try {
    localStorage.setItem(PRIVACY_MODE_STORAGE_KEY, enabled ? 'true' : 'false');
  } catch {
    // Ignore storage errors in restricted environments
  }
}

export function maskPatientId(id?: string | null, fallbackSeed = 'ANON'): string {
  const code = shortHash4((id || fallbackSeed).trim() || 'ANON');
  return `PRX-${code}`;
}

export function maskPatientName(
  name?: string | null,
  id?: string | null,
  lang?: string
): string {
  const maskedId = maskPatientId(id, name || 'ANON');
  const isBn = Boolean(lang && lang.toLowerCase().startsWith('bn'));
  return isBn ? `রোগী #${maskedId}` : `Patient #${maskedId}`;
}

export function maskContactInfo(value?: string | null): string {
  const raw = (value || '').trim();
  if (!raw) return '';
  if (raw.includes('@')) {
    const [local, domain] = raw.split('@');
    const prefix = local ? local[0] : '*';
    return `${prefix}***@${domain || '***'}`;
  }
  if (raw.length <= 4) return '****';
  return `${raw.slice(0, 3)}${'*'.repeat(Math.max(2, raw.length - 5))}${raw.slice(-2)}`;
}
