import React from 'react';
import { useTranslation } from 'react-i18next';
import { CheckCircle2, AlertTriangle, ChevronRight, Cpu } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { PrescriptionAnalysisResult } from '@/types';

interface ClinicalPipelineTraceProps {
  result: PrescriptionAnalysisResult;
  privacyMode?: boolean;
}

interface PipelineStage {
  id: number;
  title: string;
  metric: string;
  status: 'ok' | 'warn' | 'critical';
}

const BN_DIGITS = ['০', '১', '২', '৩', '৪', '৫', '৬', '৭', '৮', '৯'];

function toBnDigits(value: number | string): string {
  return String(value).replace(/\d/g, (d) => BN_DIGITS[Number(d)] ?? d);
}

class PipelineErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return null;
    }
    return this.props.children;
  }
}

const ClinicalPipelineTraceInner: React.FC<ClinicalPipelineTraceProps> = ({
  result,
  privacyMode = false,
}) => {
  const { i18n } = useTranslation();
  const isBn = (i18n.language || 'bn').toLowerCase().startsWith('bn');

  const medsCount = result.extracted_prescription?.length ?? result.summary?.medicine_count ?? 0;
  const issueCount = (result.extracted_prescription || []).reduce(
    (acc, med) => acc + (med.issues?.length ?? 0),
    0
  );
  const ddiCount = result.drug_interactions?.length ?? 0;
  const rxAlertCount = result.prescription_level_alerts?.length ?? 0;
  const totalAlerts = ddiCount + rxAlertCount + issueCount;

  const riskScore = Math.round(result.clinical_risk?.risk_score ?? 0);
  const ctx = result.patient_context;
  const hasLabsOrHistory = Boolean(
    ctx &&
      (ctx.egfr !== undefined ||
        ctx.creatinine !== undefined ||
        ctx.hba1c !== undefined ||
        (ctx.conditions?.length ?? 0) > 0 ||
        (ctx.allergies?.length ?? 0) > 0)
  );

  const stages: PipelineStage[] = [
    {
      id: 1,
      title: isBn ? 'Vision OCR ও সিনট্যাক্স' : 'Vision OCR & Syntax',
      metric: isBn
        ? `${toBnDigits(medsCount)}টি ওষুধ শনাক্ত`
        : `${medsCount} ${medsCount === 1 ? 'med' : 'meds'} parsed`,
      status: medsCount > 0 ? 'ok' : 'warn',
    },
    {
      id: 2,
      title: isBn ? 'DGDA ও RxNorm' : 'DGDA & RxNorm',
      metric: isBn ? 'DGDA ও RxNorm যাচাই' : 'Catalog mapped',
      status: 'ok',
    },
    {
      id: 3,
      title: isBn ? 'নলেজ গ্রাফ ও গার্ডরেল' : 'Knowledge Graph & Rules',
      metric:
        totalAlerts > 0
          ? isBn
            ? `${toBnDigits(totalAlerts)}টি সতর্কতা`
            : `${totalAlerts} ${totalAlerts === 1 ? 'alert' : 'alerts'}`
          : isBn
          ? '০টি ঝুঁকি'
          : '0 risks',
      status:
        totalAlerts === 0
          ? 'ok'
          : riskScore >= 70 || (result.summary?.critical_issues_count ?? 0) > 0
          ? 'critical'
          : 'warn',
    },
    {
      id: 4,
      title: 'XGBoost v2 & SHAP',
      metric: isBn ? `ঝুঁকি: ${toBnDigits(riskScore)}/১০০` : `Risk: ${riskScore}/100`,
      status: riskScore >= 70 ? 'critical' : riskScore >= 40 ? 'warn' : 'ok',
    },
    {
      id: 5,
      title: isBn ? 'ল্যাব ও ইতিহাস' : 'Longitudinal Context',
      metric: hasLabsOrHistory
        ? isBn
          ? 'ল্যাব ও ইতিহাস যুক্ত'
          : 'Labs & history linked'
        : isBn
        ? 'বেসলাইন প্রোফাইল'
        : 'Baseline profile',
      status: 'ok',
    },
    {
      id: 6,
      title: isBn ? 'বাংলা সহায়িকা ও FHIR' : 'Companion & FHIR',
      metric: privacyMode
        ? isBn
          ? 'FHIR R4 • গোপন মোড'
          : 'FHIR R4 • Masked'
        : isBn
        ? 'বাংলা TTS • FHIR R4'
        : 'BN TTS • FHIR R4',
      status: 'ok',
    },
  ];

  const getStatusClasses = (status: PipelineStage['status']) => {
    if (status === 'critical') {
      return {
        border: 'border-rose-300/80 dark:border-rose-800/70 bg-rose-50/60 dark:bg-rose-950/20',
        text: 'text-rose-700 dark:text-rose-300',
        Icon: AlertTriangle,
      };
    }
    if (status === 'warn') {
      return {
        border: 'border-amber-300/80 dark:border-amber-800/70 bg-amber-50/60 dark:bg-amber-950/20',
        text: 'text-amber-700 dark:text-amber-300',
        Icon: AlertTriangle,
      };
    }
    return {
      border: 'border-emerald-300/70 dark:border-emerald-800/60 bg-emerald-50/40 dark:bg-emerald-950/15',
      text: 'text-emerald-700 dark:text-emerald-300',
      Icon: CheckCircle2,
    };
  };

  return (
    <div
      data-testid="clinical-pipeline-trace"
      className="rounded-xl border border-border bg-card/80 px-3.5 py-2.5 shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
          <Cpu className="h-3.5 w-3.5 text-primary" />
          <span>
            {isBn ? '৬-ধাপের ক্লিনিক্যাল এআই পাইপলাইন' : '6-Stage Clinical Agent Pipeline'}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {typeof result.meta?.latency_ms === 'number' && result.meta.latency_ms > 0 && (
            <span className="text-[10px] font-mono text-muted-foreground">
              {isBn
                ? `${toBnDigits(Math.round(result.meta.latency_ms))} ms`
                : `${Math.round(result.meta.latency_ms)} ms`}
            </span>
          )}
          <Badge
            variant="outline"
            className="text-[10px] px-1.5 py-0 border-emerald-500/40 text-emerald-700 dark:text-emerald-300 bg-emerald-500/10"
          >
            {isBn ? 'যাচাইকৃত' : 'Verified'}
          </Badge>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        {stages.map((stage, idx) => {
          const { border, text, Icon } = getStatusClasses(stage.status);
          return (
            <div key={stage.id} className="relative flex items-center">
              <div
                className={`w-full rounded-lg border px-2.5 py-1.5 transition-colors ${border}`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[10px] font-mono font-bold text-muted-foreground">
                    0{stage.id}
                  </span>
                  <Icon className={`h-3 w-3 shrink-0 ${text}`} />
                </div>
                <div className="text-[11px] font-semibold text-foreground truncate mt-0.5">
                  {stage.title}
                </div>
                <div className={`text-[10px] font-medium truncate ${text}`}>
                  {stage.metric}
                </div>
              </div>
              {idx < stages.length - 1 && (
                <ChevronRight
                  className="hidden lg:block h-3 w-3 text-muted-foreground/60 shrink-0 -mx-1 z-10"
                  aria-hidden="true"
                />
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export const ClinicalPipelineTrace: React.FC<ClinicalPipelineTraceProps> = (props) => (
  <PipelineErrorBoundary>
    <ClinicalPipelineTraceInner {...props} />
  </PipelineErrorBoundary>
);
