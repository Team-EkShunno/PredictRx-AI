import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Cell,
  ReferenceLine,
} from 'recharts';
import { ShapContribution } from '@/types';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { HelpCircle, AlertTriangle, ShieldCheck } from 'lucide-react';

import {
  localizeObservedValue,
  localizeShapCategory,
  localizeShapDescription,
  localizeShapFeatureName,
} from '@/utils/clinicalLocalization';

interface ShapChartProps {
  features: ShapContribution[];
  isDemo?: boolean;
}

type RiskHeadFilter = 'ALL' | 'AKI' | 'GI' | 'CV';

function matchesRiskHead(f: ShapContribution, head: RiskHeadFilter): boolean {
  if (head === 'ALL') return true;
  const text = `${f.feature} ${f.category} ${f.clinical_explanation}`.toLowerCase();
  if (head === 'AKI') {
    return /renal|egfr|creatinine|ckd|aki|nephro|triple whammy|nsaid|ketorolac/.test(text);
  }
  if (head === 'GI') {
    return /gi|gastro|bleed|hemorrhage|ulcer|anticoagulant|steroid|corticosteroid|nsaid|ketorolac|hepatic|duration/.test(text);
  }
  return /cardio|qt|arrhythmia|torsades|interaction|collision|polypharmacy|age|hyperkalemia|bp|hypertension/.test(text);
}

export const ShapWaterfallChart: React.FC<ShapChartProps> = ({ features, isDemo = true }) => {
  const { t, i18n } = useTranslation(['analysis', 'common']);
  const isBn = Boolean(i18n.language && i18n.language.startsWith('bn'));
  const [activeHead, setActiveHead] = useState<RiskHeadFilter>('ALL');

  const filteredFeatures = features.filter((f) => matchesRiskHead(f, activeHead));
  const displayFeatures = filteredFeatures.length > 0 ? filteredFeatures : features;

  // Sort descending by magnitude of impact
  const sortedData = [...displayFeatures].sort((a, b) => Math.abs(b.impact_score) - Math.abs(a.impact_score));

  const lang = i18n.language;
  const chartData = sortedData.map((f) => ({
    name: localizeShapFeatureName(f.feature, lang),
    originalName: f.feature,
    score: Number((f.impact_score * 100).toFixed(1)),
    category: localizeShapCategory(f.category, lang),
    rawScore: f.impact_score,
    explanation: localizeShapDescription(f.clinical_explanation, lang),
    value: localizeObservedValue(f.value, lang),
  }));

  return (
    <Card className="border-border shadow-sm">
      <CardHeader>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <div className="flex items-center space-x-2">
              <CardTitle className="text-base font-bold">
                {t('results.shap.title', 'Explainable AI (XAI): SHAP Risk Factor Contributions')}
              </CardTitle>
              <Badge variant="outline" className="border-teal-500/30 text-teal-600 dark:text-teal-400 font-mono text-[10px]">
                XAI Layer
              </Badge>
            </div>
            <CardDescription className="text-xs mt-1">
              {t('results.shap.subtitle', 'Shapley Additive Explanations decompose the overall adverse clinical risk into patient-specific factor weights.')}
            </CardDescription>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5 text-[11px]">
              {(
                [
                  { id: 'ALL', label: isBn ? 'সব ড্রাইভার' : 'All Drivers' },
                  { id: 'AKI', label: isBn ? 'AKI / কিডনি' : 'AKI / Renal' },
                  { id: 'GI', label: isBn ? 'GI রক্তক্ষরণ' : 'GI Bleed' },
                  { id: 'CV', label: isBn ? 'কার্ডিওভাস্কুলার' : 'Cardiovascular' },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveHead(tab.id)}
                  className={`px-2.5 py-1 rounded-md font-medium transition ${
                    activeHead === tab.id
                      ? 'bg-background text-foreground shadow-sm'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
            <div className="flex items-center space-x-3 text-xs">
              <span className="flex items-center space-x-1">
                <span className="h-3 w-3 rounded bg-red-500" />
                <span className="text-muted-foreground">{t('results.shap.increasesRisk', 'Increases Risk (+)')}</span>
              </span>
              <span className="flex items-center space-x-1">
                <span className="h-3 w-3 rounded bg-emerald-600" />
                <span className="text-muted-foreground">{t('results.shap.protective', 'Protective / Dampener (-)')}</span>
              </span>
            </div>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-6">
        {/* Recharts Bar Chart */}
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              layout="vertical"
              data={chartData}
              margin={{ top: 10, right: 30, left: 20, bottom: 5 }}
            >
              <XAxis
                type="number"
                domain={[-40, 50]}
                tickFormatter={(v) => `${v > 0 ? '+' : ''}${v}%`}
                fontSize={11}
              />
              <YAxis
                type="category"
                dataKey="name"
                width={200}
                fontSize={11}
                tick={{ fill: 'currentColor', opacity: 0.8 }}
              />
              <Tooltip
                content={({ active, payload }) => {
                  if (active && payload && payload.length) {
                    const data = payload[0].payload;
                    const isPositive = data.rawScore > 0;
                    return (
                      <div className="rounded-lg border border-border bg-popover p-3 shadow-lg text-xs max-w-xs">
                        <p className="font-bold text-foreground">{data.name}</p>
                        <p className="text-muted-foreground mt-0.5">
                          {t('results.shap.value', 'Value:')} <span className="font-medium text-foreground">{String(data.value)}</span>
                        </p>
                        <div className="my-1.5 flex items-center space-x-1.5 font-semibold">
                          <span>{t('results.shap.riskShift', 'Risk Shift:')}</span>
                          <span className={isPositive ? 'text-red-600' : 'text-emerald-600'}>
                            {isPositive
                              ? (isBn ? `+${data.score}% প্রতিকূল ঝুঁকি বৃদ্ধি` : `+${data.score}% adverse risk contribution`)
                              : (isBn ? `${data.score}% ঝুঁকি প্রশমন` : `${data.score}% risk attenuation`)}
                          </span>
                        </div>
                        <p className="text-[11px] text-muted-foreground mt-1 border-t border-border pt-1">
                          {data.explanation}
                        </p>
                      </div>
                    );
                  }
                  return null;
                }}
              />
              <ReferenceLine x={0} stroke="#94a3b8" strokeDasharray="3 3" />
              <Bar dataKey="score" radius={[4, 4, 4, 4]} barSize={18}>
                {chartData.map((entry, index) => (
                  <Cell
                    key={`cell-${index}`}
                    fill={entry.rawScore > 0 ? '#ef4444' : '#059669'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Explainability Breakdown Cards */}
        <div className="space-y-3">
          <h4 className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
            {t('results.shap.breakdownHeader', 'Clinician Factor Interpretability Breakdown')}
          </h4>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {displayFeatures.map((f, idx) => (
              <div
                key={idx}
                className="p-3 rounded-lg border border-border bg-muted/20 flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-xs text-foreground">{localizeShapFeatureName(f.feature, lang)}</span>
                    <Badge
                      variant={f.impact_score > 0 ? 'critical' : 'success'}
                      className="text-[10px] font-mono"
                    >
                      {f.impact_score > 0
                        ? (isBn ? `+${(f.impact_score * 100).toFixed(0)}% ঝুঁকি` : `+${(f.impact_score * 100).toFixed(0)}% Risk`)
                        : (isBn ? `${(f.impact_score * 100).toFixed(0)}% সুরক্ষা` : `${(f.impact_score * 100).toFixed(0)}% Shield`)}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-muted-foreground mt-1.5 leading-relaxed">
                    {localizeShapDescription(f.clinical_explanation, lang)}
                  </p>
                </div>
                <div className="mt-2 pt-2 border-t border-border/50 flex items-center justify-between text-[10px] text-muted-foreground">
                  <span>{t('results.shap.category', 'Category:')} {localizeShapCategory(f.category, lang)}</span>
                  <span>{t('results.shap.observed', 'Observed:')} <strong className="text-foreground">{localizeObservedValue(f.value, lang)}</strong></span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Clinical Interpretation Guide */}
        <div className="p-3 rounded-lg bg-teal-50/70 dark:bg-teal-950/30 border border-teal-200 dark:border-teal-900 text-xs">
          <div className="flex items-start space-x-2.5">
            <HelpCircle className="h-4 w-4 text-teal-700 dark:text-teal-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-teal-950 dark:text-teal-200">
                {t('results.shap.guideTitle', 'Understanding SHAP Values in Clinical Practice')}
              </p>
              <p className="text-[11px] text-teal-900/80 dark:text-teal-300/80 mt-0.5 leading-relaxed">
                {t('results.shap.guideDesc', "SHAP values quantify each patient variable's contribution relative to baseline cohort incidence. Red bars represent risk escalators (such as off-label duration or acute renal impairment), whereas green bars represent stabilizing baseline buffers.")}
              </p>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
};
