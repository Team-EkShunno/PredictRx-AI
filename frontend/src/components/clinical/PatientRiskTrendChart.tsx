import React, { Component, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
} from 'recharts';
import { TrendingUp, TrendingDown, Minus, Activity, Calendar } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Patient, PrescriptionAnalysisResult } from '@/types';
import { formatDate } from '@/lib/utils';

interface PatientRiskTrendChartProps {
  prescriptions: PrescriptionAnalysisResult[];
  patient?: Patient | null;
}

interface TrendPoint {
  dateLabel: string;
  prescriptionId: string;
  riskScore: number;
  egfr: number | null;
  hba1c: number | null;
  creatinine: number | null;
}

class TrendErrorBoundary extends Component<
  { children: React.ReactNode; fallbackText: string },
  { hasError: boolean }
> {
  constructor(props: { children: React.ReactNode; fallbackText: string }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="p-4 rounded-lg border border-border text-xs text-muted-foreground">
          {this.props.fallbackText}
        </div>
      );
    }
    return this.props.children;
  }
}

export const PatientRiskTrendChart: React.FC<PatientRiskTrendChartProps> = ({
  prescriptions,
  patient,
}) => {
  const { i18n } = useTranslation();
  const lang = i18n.language || 'bn';
  const isBn = lang.toLowerCase().startsWith('bn');

  const points = useMemo<TrendPoint[]>(() => {
    const sorted = [...(prescriptions || [])].sort((a, b) => {
      const ta = new Date(a.timestamp || 0).getTime();
      const tb = new Date(b.timestamp || 0).getTime();
      return ta - tb;
    });

    return sorted.map((rx, idx) => ({
      dateLabel: rx.timestamp ? formatDate(rx.timestamp, isBn ? 'bn' : 'en') : `#${idx + 1}`,
      prescriptionId: rx.prescription_id || `RX-${idx + 1}`,
      riskScore: Math.round(Number(rx.clinical_risk?.risk_score ?? 0)),
      egfr: typeof rx.patient_context?.egfr === 'number' ? rx.patient_context.egfr : null,
      hba1c: typeof rx.patient_context?.hba1c === 'number' ? rx.patient_context.hba1c : null,
      creatinine: typeof rx.patient_context?.creatinine === 'number' ? rx.patient_context.creatinine : null,
    }));
  }, [prescriptions, isBn]);

  const hasEgfr = points.some((p) => p.egfr !== null);
  const hasHba1c = points.some((p) => p.hba1c !== null);

  const trendInfo = useMemo(() => {
    if (points.length < 2) return null;
    const first = points[0].riskScore;
    const last = points[points.length - 1].riskScore;
    const delta = Math.round(last - first);
    const deltaStr = `${delta > 0 ? '+' : ''}${delta} ${isBn ? 'পয়েন্ট' : 'pts'}`;
    if (delta >= 5) {
      return {
        status: 'ESCALATING' as const,
        label: isBn ? `ঝুঁকি বাড়ছে (${deltaStr})` : `Escalating (${deltaStr})`,
        variant: 'critical' as const,
        Icon: TrendingUp,
      };
    }
    if (delta <= -5) {
      return {
        status: 'IMPROVING' as const,
        label: isBn ? `উন্নতি হচ্ছে (${deltaStr})` : `Improving (${deltaStr})`,
        variant: 'success' as const,
        Icon: TrendingDown,
      };
    }
    return {
      status: 'STABLE' as const,
      label: isBn ? `স্থিতিশীল (${deltaStr})` : `Stable (${deltaStr})`,
      variant: 'outline' as const,
      Icon: Minus,
    };
  }, [points, isBn]);

  return (
    <TrendErrorBoundary
      fallbackText={isBn ? 'রোগীর ট্রেন্ড চার্ট লোড করা যায়নি।' : 'Longitudinal risk trend unavailable.'}
    >
      <Card className="border-border shadow-sm">
        <CardHeader className="pb-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-primary" />
                <CardTitle className="text-sm font-bold">
                  {isBn
                    ? 'দীর্ঘমেয়াদী ঝুঁকি ও ল্যাব ট্রেন্ড'
                    : 'Longitudinal Risk & Complication Trend'}
                </CardTitle>
              </div>
              <CardDescription className="text-xs mt-0.5">
                {isBn
                  ? 'বিভিন্ন ভিজিট ও প্রেসক্রিপশন জুড়ে রোগীর ক্লিনিক্যাল ঝুঁকি এবং কিডনি/ডায়াবেটিক বায়োমার্কারের পরিবর্তন।'
                  : 'Chronological trajectory of clinical risk score and key biomarkers across visits.'}
              </CardDescription>
            </div>

            {trendInfo && (
              <Badge variant={trendInfo.variant} className="text-xs self-start sm:self-center">
                <trendInfo.Icon className="h-3.5 w-3.5 mr-1" />
                {trendInfo.label}
              </Badge>
            )}
          </div>
        </CardHeader>

        <CardContent>
          {points.length < 2 ? (
            <div className="p-4 rounded-xl border border-dashed border-border bg-muted/20 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
              <div className="flex items-start gap-2.5">
                <Calendar className="h-4 w-4 text-primary shrink-0 mt-0.5" />
                <div>
                  <p className="font-semibold text-foreground">
                    {isBn
                      ? 'বেসলাইন নির্ধারিত হয়েছে — পরবর্তী ভিজিটের পর ট্রেন্ড দেখা যাবে'
                      : 'Baseline established — trend will appear after the next visit'}
                  </p>
                  <p className="text-muted-foreground mt-0.5">
                    {points.length === 1
                      ? isBn
                        ? `সর্বশেষ রেকর্ড (${points[0].prescriptionId}): ঝুঁকি স্কোর ${points[0].riskScore}/100`
                        : `Latest record (${points[0].prescriptionId}): Risk Score ${points[0].riskScore}/100`
                      : isBn
                      ? 'এখনো কোনো প্রেসক্রিপশন অ্যানালাইসিস রেকর্ড পাওয়া যায়নি।'
                      : 'No prescription analysis records recorded yet.'}
                  </p>
                </div>
              </div>
              {patient && (
                <div className="flex flex-wrap gap-2 text-[11px] font-mono text-muted-foreground">
                  {typeof patient.egfr === 'number' && (
                    <span className="px-2 py-0.5 rounded bg-card border border-border">
                      eGFR: {patient.egfr}
                    </span>
                  )}
                  {typeof patient.hba1c === 'number' && (
                    <span className="px-2 py-0.5 rounded bg-card border border-border">
                      HbA1c: {patient.hba1c}%
                    </span>
                  )}
                  {typeof patient.creatinine === 'number' && (
                    <span className="px-2 py-0.5 rounded bg-card border border-border">
                      S.Cr: {patient.creatinine}
                    </span>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-4 text-[11px] text-muted-foreground">
                <span className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-red-500" />
                  {isBn ? 'ক্লিনিক্যাল ঝুঁকি স্কোর (0-100)' : 'Clinical Risk Score (0-100)'}
                </span>
                {hasEgfr && (
                  <span className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-teal-500" />
                    eGFR (mL/min)
                  </span>
                )}
                {hasHba1c && (
                  <span className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-amber-500" />
                    HbA1c (%)
                  </span>
                )}
              </div>

              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={points} margin={{ top: 10, right: 20, left: 0, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="dateLabel" fontSize={11} tick={{ fill: 'currentColor', opacity: 0.75 }} />
                    <YAxis yAxisId="risk" domain={[0, 100]} fontSize={11} tick={{ fill: 'currentColor', opacity: 0.75 }} />
                    {hasEgfr && (
                      <YAxis
                        yAxisId="egfr"
                        orientation="right"
                        domain={[0, 120]}
                        fontSize={11}
                        tick={{ fill: 'currentColor', opacity: 0.65 }}
                      />
                    )}
                    <ReferenceLine yAxisId="risk" y={70} stroke="#ef4444" strokeDasharray="3 3" opacity={0.5} />
                    <Tooltip
                      content={({ active, payload }) => {
                        if (!active || !payload || !payload.length) return null;
                        const pt = payload[0].payload as TrendPoint;
                        return (
                          <div className="rounded-lg border border-border bg-popover p-2.5 shadow-lg text-xs space-y-1">
                            <p className="font-bold text-foreground">
                              {pt.prescriptionId} ({pt.dateLabel})
                            </p>
                            <p className="text-red-500 font-semibold">
                              {isBn ? 'ঝুঁকি স্কোর:' : 'Risk Score:'} {pt.riskScore}/100
                            </p>
                            {pt.egfr !== null && (
                              <p className="text-teal-500">eGFR: {pt.egfr} mL/min</p>
                            )}
                            {pt.hba1c !== null && (
                              <p className="text-amber-500">HbA1c: {pt.hba1c}%</p>
                            )}
                            {pt.creatinine !== null && (
                              <p className="text-muted-foreground">S.Cr: {pt.creatinine} mg/dL</p>
                            )}
                          </div>
                        );
                      }}
                    />
                    <Line
                      yAxisId="risk"
                      type="monotone"
                      dataKey="riskScore"
                      stroke="#ef4444"
                      strokeWidth={2.5}
                      dot={{ r: 4 }}
                      activeDot={{ r: 6 }}
                    />
                    {hasEgfr && (
                      <Line
                        yAxisId="egfr"
                        type="monotone"
                        dataKey="egfr"
                        stroke="#14b8a6"
                        strokeWidth={2}
                        dot={{ r: 3.5 }}
                        connectNulls
                      />
                    )}
                    {hasHba1c && (
                      <Line
                        yAxisId="risk"
                        type="monotone"
                        dataKey="hba1c"
                        stroke="#f59e0b"
                        strokeWidth={1.8}
                        strokeDasharray="4 2"
                        dot={{ r: 3 }}
                        connectNulls
                      />
                    )}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </TrendErrorBoundary>
  );
};
