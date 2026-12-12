import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AlertTriangle, CheckCircle2, Crosshair, Eye, EyeOff, ZoomIn, ZoomOut } from 'lucide-react';

export interface ProvenanceIssue {
  code: string;
  severity: string;
  message: string;
}

export interface ProvenanceMedicine {
  brand_name: string;
  generic_name?: string | null;
  dosage_syntax?: string | null;
  duration_days?: number | null;
  syntax_valid: boolean;
  issues?: ProvenanceIssue[];
  confidence?: number;
  bbox?: [number, number, number, number] | number[] | { x: number; y: number; width: number; height: number } | null;
}

interface PrescriptionProvenanceViewerProps {
  imageUrl?: string | null;
  medicines: ProvenanceMedicine[];
  selectedIndex: number | null;
  onSelectMedicine: (index: number | null) => void;
}

function normalizeBbox(bbox: unknown): [number, number, number, number] | null {
  if (bbox && typeof bbox === 'object' && !Array.isArray(bbox)) {
    const obj = bbox as Record<string, unknown>;
    if (
      typeof obj.x === 'number' &&
      typeof obj.y === 'number' &&
      typeof obj.width === 'number' &&
      typeof obj.height === 'number'
    ) {
      const ymin = Math.max(0, Math.min(1000, obj.y * 1000));
      const xmin = Math.max(0, Math.min(1000, obj.x * 1000));
      const ymax = Math.max(0, Math.min(1000, (obj.y + obj.height) * 1000));
      const xmax = Math.max(0, Math.min(1000, (obj.x + obj.width) * 1000));
      return ymin < ymax && xmin < xmax ? [ymin, xmin, ymax, xmax] : null;
    }
    return null;
  }
  if (!Array.isArray(bbox) || bbox.length !== 4) return null;
  const [ymin, xmin, ymax, xmax] = bbox;
  if (
    typeof ymin === 'number' &&
    typeof xmin === 'number' &&
    typeof ymax === 'number' &&
    typeof xmax === 'number' &&
    ymin >= 0 &&
    xmin >= 0 &&
    ymax <= 1000 &&
    xmax <= 1000 &&
    ymin < ymax &&
    xmin < xmax
  ) {
    return [ymin, xmin, ymax, xmax];
  }
  return null;
}

function isValidBbox(bbox: unknown): boolean {
  return normalizeBbox(bbox) !== null;
}

function getSeverityTier(med: ProvenanceMedicine): 'CRITICAL' | 'WARNING' | 'SAFE' {
  const issues = med.issues || [];
  if (!med.syntax_valid || issues.some((i) => i.severity === 'CRITICAL')) return 'CRITICAL';
  if (issues.some((i) => i.severity === 'WARNING')) return 'WARNING';
  return 'SAFE';
}

export const PrescriptionProvenanceViewer: React.FC<PrescriptionProvenanceViewerProps> = ({
  imageUrl,
  medicines,
  selectedIndex,
  onSelectMedicine,
}) => {
  const { i18n } = useTranslation();
  const isBn = Boolean(i18n.language && i18n.language.toLowerCase().startsWith('bn'));
  const [showBoxes, setShowBoxes] = useState(true);
  const [zoom, setZoom] = useState<number>(1);

  const toBnDigits = (n: number) => String(n).replace(/\d/g, (d) => '০১২৩৪৫৬৭৮৯'[Number(d)] ?? d);

  const localizedCount = medicines.filter((m) => isValidBbox(m.bbox)).length;
  const selectedMed = selectedIndex !== null ? medicines[selectedIndex] : null;

  if (!imageUrl) {
    return null;
  }

  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
      {/* Header Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/60">
        <div className="flex items-center gap-2">
          <Crosshair className="w-4 h-4 text-teal-600 dark:text-teal-400" />
          <span className="text-sm font-semibold text-slate-800 dark:text-slate-100">
            {isBn ? 'ভিজ্যুয়াল যাচাইকরণ (ক্লিক করে মিলিয়ে নিন)' : 'Visual Provenance (Click-to-Verify)'}
          </span>
          <span className="text-xs px-2 py-0.5 rounded-full bg-teal-100 text-teal-800 dark:bg-teal-900/50 dark:text-teal-300 font-medium">
            {isBn
              ? `${toBnDigits(localizedCount)}/${toBnDigits(medicines.length)} টি চিহ্নিত`
              : `${localizedCount}/${medicines.length} mapped`}
          </span>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(1, Number((z - 0.5).toFixed(1))))}
            disabled={zoom <= 1}
            className="p-1.5 rounded-md border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-40"
            title={isBn ? 'জুম আউট' : 'Zoom Out'}
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <span className="text-xs font-mono text-slate-600 dark:text-slate-300 w-9 text-center">
            {zoom}x
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(2.5, Number((z + 0.5).toFixed(1))))}
            disabled={zoom >= 2.5}
            className="p-1.5 rounded-md border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-40"
            title={isBn ? 'জুম ইন' : 'Zoom In'}
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={() => setShowBoxes((v) => !v)}
            className="ml-1 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
          >
            {showBoxes ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
            {showBoxes ? (isBn ? 'বক্স লুকান' : 'Hide Boxes') : (isBn ? 'বক্স দেখান' : 'Show Boxes')}
          </button>
        </div>
      </div>

      {/* Image + Bounding Box Canvas */}
      <div className="relative overflow-auto max-h-[600px] bg-slate-950/5 dark:bg-slate-950 flex justify-center items-start p-3">
        <div className="relative inline-block">
          <img
            src={imageUrl}
            alt="Prescription visual provenance"
            className="block w-auto h-auto object-contain rounded-md select-none"
            style={{
              maxHeight: `${Math.round(540 * zoom)}px`,
              maxWidth: zoom === 1 ? '100%' : 'none',
            }}
          />

          <div className="absolute inset-0 pointer-events-none">
            {showBoxes &&
              medicines.map((med, idx) => {
                const coords = normalizeBbox(med.bbox);
                if (!coords) return null;
                const [ymin, xmin, ymax, xmax] = coords;
                const tier = getSeverityTier(med);
                const isSelected = selectedIndex === idx;

                const colorClasses =
                  tier === 'CRITICAL'
                    ? isSelected
                      ? 'border-red-600 bg-red-500/25 ring-2 ring-red-500/70'
                      : 'border-red-500 bg-red-500/15 hover:bg-red-500/25'
                    : tier === 'WARNING'
                    ? isSelected
                      ? 'border-amber-500 bg-amber-400/25 ring-2 ring-amber-400/70'
                      : 'border-amber-500/90 bg-amber-400/10 hover:bg-amber-400/20'
                    : isSelected
                    ? 'border-emerald-500 bg-emerald-400/25 ring-2 ring-emerald-400/70'
                    : 'border-emerald-500/80 bg-emerald-400/10 hover:bg-emerald-400/20';

                const topIssue = (med.issues || []).find((i) => i.severity === 'CRITICAL') || med.issues?.[0];

                return (
                  <button
                    key={`${med.brand_name}-${idx}`}
                    type="button"
                    onClick={() => onSelectMedicine(isSelected ? null : idx)}
                    style={{
                      top: `${ymin / 10}%`,
                      left: `${xmin / 10}%`,
                      height: `${(ymax - ymin) / 10}%`,
                      width: `${(xmax - xmin) / 10}%`,
                    }}
                    className={`pointer-events-auto absolute border-2 rounded-sm transition-all cursor-pointer focus:outline-none ${colorClasses} ${
                      isSelected ? 'z-30' : 'z-10'
                    } ${tier === 'CRITICAL' && isSelected ? 'animate-pulse' : ''}`}
                    title={`${med.brand_name}${med.dosage_syntax ? ` (${med.dosage_syntax})` : ''}`}
                  >
                    <span
                      className={`absolute -top-5 left-0 px-1.5 py-0.5 text-[10px] font-semibold rounded shadow whitespace-nowrap pointer-events-none ${
                        tier === 'CRITICAL'
                          ? 'bg-red-600 text-white'
                          : tier === 'WARNING'
                          ? 'bg-amber-500 text-slate-950'
                          : 'bg-emerald-600 text-white'
                      }`}
                    >
                      #{idx + 1} {med.brand_name}
                    </span>

                    {isSelected && topIssue && (
                      <span className="absolute left-0 top-full mt-1 px-2 py-1 text-[11px] font-medium rounded bg-slate-900 text-white shadow-lg max-w-[260px] text-left whitespace-normal pointer-events-none z-40">
                        {topIssue.message}
                      </span>
                    )}
                  </button>
                );
              })}
          </div>
        </div>
      </div>

      {/* Quick Pill Strip to Jump Between Mapped Lines */}
      <div className="px-4 py-2.5 border-t border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900 flex flex-wrap items-center gap-1.5">
        {medicines.map((med, idx) => {
          const hasBox = isValidBbox(med.bbox);
          const tier = getSeverityTier(med);
          const isSelected = selectedIndex === idx;
          return (
            <button
              key={`pill-${med.brand_name}-${idx}`}
              type="button"
              onClick={() => onSelectMedicine(isSelected ? null : idx)}
              disabled={!hasBox}
              className={`inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs font-medium border transition-colors ${
                isSelected
                  ? 'bg-slate-900 text-white border-slate-900 dark:bg-teal-600 dark:border-teal-500'
                  : hasBox
                  ? 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-200 dark:border-slate-700 hover:bg-slate-100'
                  : 'bg-slate-100 dark:bg-slate-800/40 text-slate-400 border-slate-200 dark:border-slate-800 cursor-not-allowed'
              }`}
              title={
                hasBox
                  ? (isBn ? 'প্রেসক্রিপশনের ছবিতে হাইলাইট করতে ক্লিক করুন' : 'Click to highlight on prescription image')
                  : (isBn ? 'এই লাইনের জন্য কোনো বাউন্ডিং বক্স পাওয়া যায়নি' : 'No bounding box returned for this line')
              }
            >
              {tier === 'CRITICAL' ? (
                <AlertTriangle className="w-3 h-3 text-red-500" />
              ) : (
                <CheckCircle2 className="w-3 h-3 text-emerald-500" />
              )}
              <span>
                #{idx + 1} {med.brand_name}
              </span>
            </button>
          );
        })}
        {selectedMed && (
          <button
            type="button"
            onClick={() => onSelectMedicine(null)}
            className="ml-auto text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 underline"
          >
            {isBn ? 'হাইলাইট মুছুন' : 'Clear highlight'}
          </button>
        )}
      </div>
    </div>
  );
};

export default PrescriptionProvenanceViewer;