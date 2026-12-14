import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Baby,
  BookOpen,
  Brain,
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Database,
  ExternalLink,
  FileCode2,
  FileText,
  FlaskConical,
  GitBranch,
  HeartPulse,
  Layers,
  Lock,
  Play,
  RefreshCw,
  Search,
  Server,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  TrendingDown,
} from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { MEDICAL_SAFETY_DISCLAIMER } from '@/constants';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');
const GITHUB_REPO = 'https://github.com/Team-EkShunno/PredictRx-AI';

interface BenchmarkRow {
  id: string;
  scenarioParam: string;
  scenario: string;
  hazard: string;
  baseline: string;
  baselineScore: number;
  postSafeguard: string;
  postScore: number;
  reduction: string;
  substitution: string;
  statusTone: 'success' | 'info';
}

interface EndpointSpec {
  method: 'GET' | 'POST';
  path: string;
  auth: string;
  tag: string;
  liveHref: string;
  appRoute: string;
  appRouteLabel: string;
  summary: string;
  summaryBn: string;
}

interface ReadinessPayload {
  ready?: boolean;
  version?: string;
  checks?: {
    database?: boolean;
    dgda_catalog_count?: number;
    ml_model_loaded?: boolean;
    ml_models_loaded?: string[];
    clinical_rag_loaded?: boolean;
    redis?: string;
    pdf_engine_ready?: boolean;
    opencv_available?: boolean;
  };
}

const RISK_REDUCTION_BENCHMARKS: BenchmarkRow[] = [
  {
    id: 'GOLDEN_01',
    scenarioParam: 'GOLDEN_01_CKD_KETOROLAC',
    scenario: 'GOLDEN_01 — CKD Stage 3a + Ketorolac (eGFR 34.5)',
    hazard: 'Dual nephrotoxic ARB (Olmesartan) + Ketorolac 14d course (>5d ceiling)',
    baseline: '85.9% (CRITICAL · 1 interaction · 1 alert)',
    baselineScore: 85.9,
    postSafeguard: '43.7% (MODERATE · 0 interactions · 0 alerts)',
    postScore: 43.7,
    reduction: '-42.2 pp',
    substitution: 'Ketorolac -> Paracetamol MR',
    statusTone: 'success',
  },
  {
    id: 'GOLDEN_02',
    scenarioParam: 'GOLDEN_02_TRIPLE_WHAMMY',
    scenario: 'GOLDEN_02 — Triple Whammy Cascade (Age 71)',
    hazard: 'Diclofenac + Ramipril + Furosemide acute glomerular collapse',
    baseline: '86.2% (CRITICAL · 2 interactions)',
    baselineScore: 86.2,
    postSafeguard: '74.4% (CRITICAL · 1 interaction)',
    postScore: 74.4,
    reduction: '-11.8 pp',
    substitution: 'Deprescribe NSAID -> Topical Gel',
    statusTone: 'info',
  },
  {
    id: 'GOLDEN_03',
    scenarioParam: 'GOLDEN_03_PEDIATRIC_ASPIRIN',
    scenario: 'GOLDEN_03 — Pediatric Aspirin Reye Syndrome (Age 8)',
    hazard: 'Aspirin 300mg in febrile viral infection (fatal Reye syndrome risk)',
    baseline: '84.0% (CRITICAL · 1 pediatric alert)',
    baselineScore: 84.0,
    postSafeguard: '12.0% (LOW RISK · 0 alerts)',
    postScore: 12.0,
    reduction: '-72.0 pp',
    substitution: 'Aspirin -> Paracetamol Syrup 120mg/5ml',
    statusTone: 'success',
  },
  {
    id: 'GOLDEN_04',
    scenarioParam: 'GOLDEN_04_PORAG_DLB',
    scenario: 'GOLDEN_04 — Lewy Body Dementia Polypharmacy (63M)',
    hazard: 'Quetiapine vs Levodopa dopamine receptor balance + Postural hypotension',
    baseline: '32.0% (MODERATE · 1 alert)',
    baselineScore: 32.0,
    postSafeguard: '18.5% (LOW RISK · 0 alerts)',
    postScore: 18.5,
    reduction: '-13.5 pp',
    substitution: 'Dose Titration + BP Monitoring',
    statusTone: 'info',
  },
  {
    id: 'GOLDEN_05',
    scenarioParam: 'GOLDEN_05_ABDUR_RAHMAN_CKD4',
    scenario: 'GOLDEN_05 — CKD Stage 4 Nephrology Benchmark (65M)',
    hazard: 'Metformin 1000mg BD at eGFR 28.4 (Lactic Acidosis Contraindication)',
    baseline: '48.0% (HIGH RISK · 2 alerts)',
    baselineScore: 48.0,
    postSafeguard: '22.0% (LOW RISK · 0 alerts)',
    postScore: 22.0,
    reduction: '-26.0 pp',
    substitution: 'Metformin -> Linagliptin 5mg OD (Renal Safe)',
    statusTone: 'success',
  },
];

const API_ENDPOINTS: EndpointSpec[] = [
  {
    method: 'POST',
    path: '/api/v1/predict-rx/analyze',
    auth: 'Optional Clinician JWT',
    tag: 'CDSS Core Orchestrator',
    liveHref: `${API_BASE_URL}/docs#/CDSS%20Core%20Engine/analyze_prescription_endpoint_api_v1_predict_rx_analyze_post`,
    appRoute: '/analyze',
    appRouteLabel: 'Live Prescription Analyzer',
    summary: 'Full 8-Stage CDSS Orchestration: Vision OCR + DGDA Grounding + 5-Domain Guardrails + XGBoost Risk + SHAP',
    summaryBn: 'সম্পূর্ণ ৮-ধাপের সিডিএসএস প্রসেসিং: ভিশন ওসিআর, ৪০৮ ড্রাগ গ্রাউন্ডিং, ৫-ডোমেইন সেফগার্ড ও এক্সজিবুস্ট রিস্ক স্কোরের সাথে সেফার অল্টারনেটিভ।',
  },
  {
    method: 'GET',
    path: '/api/v1/predict-rx/scenarios',
    auth: 'Public',
    tag: 'Golden Demo Benchmark',
    liveHref: `${API_BASE_URL}/docs#/CDSS%20Core%20Engine/list_demo_scenarios_api_v1_predict_rx_scenarios_get`,
    appRoute: '/analyze',
    appRouteLabel: 'Scenario Fast-Path Picker',
    summary: 'List pre-computed Golden Benchmark Clinical Scenarios (<15ms instant serve)',
    summaryBn: '১৫ মি.সে.-এর কম সময়ে ফাস্ট-পাথে টেস্টের জন্য ৫টি গোল্ডেন বেঞ্চমার্ক ক্লিনিক্যাল সিনারিও তালিকা।',
  },
  {
    method: 'GET',
    path: '/ready',
    auth: 'Public',
    tag: 'System Diagnostics',
    liveHref: `${API_BASE_URL}/ready`,
    appRoute: '/docs',
    appRouteLabel: 'Live System Telemetry Probe',
    summary: 'Deep system health probe: PostgreSQL, Redis, XGBoost ML, DGDA Master Catalog, and WeasyPrint PDF Engine',
    summaryBn: 'সিস্টেম রেডিনেস প্রোব: পোস্টগ্রেসকিউএল, রেডিস, এক্সজিবুস্ট এমএল এবং ৪০৮ ড্রাগ ডাটাবেস প্রস্তুত কিনা যাচাই।',
  },
  {
    method: 'POST',
    path: '/api/v1/predict-rx/tts',
    auth: 'Public',
    tag: 'Bangla Patient Audio Companion',
    liveHref: `${API_BASE_URL}/docs#/CDSS%20Core%20Engine/generate_tts_endpoint_api_v1_predict_rx_tts_post`,
    appRoute: '/bangla-companion',
    appRouteLabel: 'Bangla Audio Voice Companion',
    summary: 'Synthesize audio voice in Bengali/English with in-memory MD5 cache (<50ms audio stream)',
    summaryBn: 'বাংলা এবং ইংরেজি ভাষায় উচ্চারণসহ প্রেসক্রিপশন নির্দেশিকার অডিও প্রস্তুতকরণ।',
  },
  {
    method: 'POST',
    path: '/api/v1/auth/login',
    auth: 'Public',
    tag: 'Auth & Security',
    liveHref: `${API_BASE_URL}/docs#/Auth%20%26%20Security/login_api_v1_auth_login_post`,
    appRoute: '/login',
    appRouteLabel: 'Clinician Login Portal',
    summary: 'Clinician authentication via email + bcrypt password hashing -> 24h JWT token',
    summaryBn: 'চিকিৎসক এবং ফার্মাসিস্টদের জন্য ইমেইল ও পাসওয়ার্ডভিত্তিক সুরক্ষিত লগইন।',
  },
  {
    method: 'POST',
    path: '/api/v1/auth/register',
    auth: 'Public',
    tag: 'Auth & Security',
    liveHref: `${API_BASE_URL}/docs#/Auth%20%26%20Security/register_api_v1_auth_register_post`,
    appRoute: '/register',
    appRouteLabel: 'Clinician Registration',
    summary: 'Self-registration for doctors and clinical pharmacists with BMDC credential validation',
    summaryBn: 'বিএমডিসি নম্বরসহ নতুন ডাক্তার ও ফার্মাসিস্টদের প্রোফাইল নিবন্ধন।',
  },
  {
    method: 'GET',
    path: '/api/v1/interactions',
    auth: 'Public',
    tag: 'Knowledge Base',
    liveHref: `${API_BASE_URL}/docs#/Knowledge%20Base/get_drug_interactions_endpoint_api_v1_interactions_get`,
    appRoute: '/drug-interactions',
    appRouteLabel: 'Drug Interaction Matrix',
    summary: 'Query 19 curated high-hazard interaction pairs by drug name or severity (MAJOR / MODERATE)',
    summaryBn: 'ড্রাগ ইন্টারঅ্যাকশন ক্যাটালগ থেকে জেনারেট করা ড্রাগের পারস্পরিক ক্রিয়া অনুসন্ধান।',
  },
];

export const DocsPage: React.FC = () => {
  const { i18n } = useTranslation(['navigation', 'common']);
  const isBn = Boolean(i18n.language && i18n.language.startsWith('bn'));

  const [readiness, setReadiness] = useState<ReadinessPayload | null>(null);
  const [probeState, setProbeState] = useState<'idle' | 'loading' | 'ok' | 'fail'>('idle');
  const [copiedCmd, setCopiedCmd] = useState(false);
  const [endpointQuery, setEndpointQuery] = useState('');
  const [methodFilter, setMethodFilter] = useState<'ALL' | 'GET' | 'POST'>('ALL');

  const fetchReadiness = async () => {
    setProbeState('loading');
    try {
      const res = await fetch(`${API_BASE_URL}/ready`);
      if (res.ok) {
        const data = (await res.json()) as ReadinessPayload;
        setReadiness(data);
        setProbeState('ok');
      } else {
        setProbeState('fail');
      }
    } catch {
      setProbeState('fail');
    }
  };

  useEffect(() => {
    fetchReadiness();
  }, []);

  const filteredEndpoints = useMemo(() => {
    const q = endpointQuery.trim().toLowerCase();
    return API_ENDPOINTS.filter((ep) => {
      if (methodFilter !== 'ALL' && ep.method !== methodFilter) return false;
      if (!q) return true;
      return (
        ep.path.toLowerCase().includes(q) ||
        ep.method.toLowerCase().includes(q) ||
        ep.tag.toLowerCase().includes(q) ||
        ep.summary.toLowerCase().includes(q) ||
        ep.summaryBn.toLowerCase().includes(q)
      );
    });
  }, [endpointQuery, methodFilter]);

  const handleCopyCommands = async () => {
    const cmds = 'pytest ai_engine/tests/\npytest backend/tests/\nnpm test';
    try {
      await navigator.clipboard.writeText(cmds);
      setCopiedCmd(true);
      window.setTimeout(() => setCopiedCmd(false), 1800);
    } catch {
      // Clipboard fallback
    }
  };

  return (
    <div className="space-y-8 pb-12">
      {/* Executive Hero Banner */}
      <section className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#061B2A] via-[#073B3A] to-[#085B58] text-white p-6 sm:p-8 border border-teal-500/20 shadow-lg">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-28 -left-20 h-80 w-80 rounded-full bg-[#18D6CF]/15 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 right-0 h-96 w-96 rounded-full bg-[#18D6CF]/15 blur-3xl"
        />

        <div className="relative space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <Badge className="bg-[#18D6CF]/20 text-[#7CF7F1] border-[#18D6CF]/40 font-bold">
                {isBn ? 'ক্লিনিক্যাল গার্ডরেল ও এআই এভিডেন্স' : 'Technical & Clinical Safeguards'}
              </Badge>
              <Badge className="bg-emerald-500/20 text-emerald-200 border-emerald-400/40">
                {isBn ? '৫টি গোল্ডেন বেঞ্চমার্ক টেস্টেড' : '5 Golden Benchmarks Validated'}
              </Badge>
            </div>

            <div className="flex items-center gap-2">
              <a
                href={`${API_BASE_URL}/docs`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full border border-[#18D6CF]/40 bg-[#18D6CF]/10 px-3 py-1.5 text-xs font-bold text-[#7CF7F1] hover:bg-[#18D6CF]/25 transition-colors"
              >
                <span>Swagger UI (/docs)</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
              <Button
                asChild
                size="sm"
                className="rounded-full bg-gradient-to-r from-[#087F70] to-[#18D6CF] hover:opacity-95 text-[#041524] text-xs font-bold gap-1.5"
              >
                <Link to="/analyze">
                  <span>{isBn ? 'অ্যানালাইজার খুলুন' : 'Open Analyzer'}</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <div className="lg:col-span-8 space-y-3">
              <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight leading-tight">
                {isBn
                  ? 'PredictRx-AI Technical & Clinical Documentation'
                  : 'PredictRx-AI Technical & Clinical Documentation'}
              </h1>
              <p className="text-xs sm:text-sm text-slate-200/95 leading-relaxed max-w-3xl">
                {isBn
                  ? 'বিচারক, চিকিৎসক ও ইঞ্জিনিয়ারদের জন্য যাচাইকৃত ঝুঁকি হ্রাস বেঞ্চমার্ক, ৫-ডোমেইন ক্লিনিক্যাল সেফগার্ড, নিউরো-সিম্বলিক নলেজ গ্রাফ এবং লাইভ REST API ও Swagger রেফারেন্স।'
                  : 'Judge & clinician reference portal documenting validated risk reduction benchmarks, 5-domain deterministic clinical safeguards, neuro-symbolic architecture, and live FastAPI Swagger endpoints.'}
              </p>

              {/* Quick Action Buttons */}
              <div className="flex flex-wrap items-center gap-2.5 pt-2">
                <Button
                  asChild
                  size="sm"
                  className="rounded-full bg-[#18D6CF] text-[#041524] hover:bg-[#18D6CF]/90 font-bold text-xs"
                >
                  <a href="#benchmarks">
                    <TrendingDown className="h-3.5 w-3.5 mr-1.5" />
                    {isBn ? 'ঝুঁকি হ্রাস প্রমাণ দেখুন' : 'Inspect Risk Reduction'}
                  </a>
                </Button>
                <Button
                  asChild
                  size="sm"
                  variant="outline"
                  className="rounded-full border-white/25 bg-white/5 text-white hover:bg-white/15 text-xs"
                >
                  <a href="#safeguards">
                    <ShieldCheck className="h-3.5 w-3.5 mr-1.5 text-[#18D6CF]" />
                    {isBn ? '৫-ডোমেইন সেফগার্ড' : '5-Domain Safeguards'}
                  </a>
                </Button>
                <Button
                  asChild
                  size="sm"
                  variant="outline"
                  className="rounded-full border-white/25 bg-white/5 text-white hover:bg-white/15 text-xs"
                >
                  <a href="#architecture">
                    <Brain className="h-3.5 w-3.5 mr-1.5 text-[#18D6CF]" />
                    {isBn ? 'আর্কিটেকচার ডায়াগ্রাম' : 'System Architecture'}
                  </a>
                </Button>
              </div>
            </div>

            {/* Live Engine Readiness Card */}
            <div className="lg:col-span-4 rounded-xl border border-white/15 bg-[#041524]/75 p-4 backdrop-blur-md space-y-3">
              <div className="flex items-center justify-between gap-2">
                <a
                  href={`${API_BASE_URL}/ready`}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center gap-2 text-xs font-semibold text-[#7CF7F1] hover:underline"
                >
                  <Server className="h-4 w-4" />
                  <span>{isBn ? 'লাইভ ব্যাকএন্ড প্রোব (/ready)' : 'Live Backend Probe (/ready)'}</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
                <button
                  type="button"
                  onClick={fetchReadiness}
                  className="inline-flex items-center gap-1 rounded-md border border-white/15 bg-white/5 px-2 py-1 text-[11px] text-slate-200 hover:bg-white/10"
                >
                  <RefreshCw className={`h-3 w-3 ${probeState === 'loading' ? 'animate-spin' : ''}`} />
                  <span>{isBn ? 'রিফ্রেশ' : 'Probe'}</span>
                </button>
              </div>

              <div className="flex items-center gap-2">
                <span
                  className={`h-2.5 w-2.5 rounded-full ${
                    probeState === 'ok'
                      ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]'
                      : probeState === 'loading'
                        ? 'bg-amber-400 animate-pulse'
                        : 'bg-slate-400'
                  }`}
                />
                <span className="text-xs font-semibold text-white">
                  {probeState === 'ok'
                    ? `Operational · v${readiness?.version || '1.0.0'}`
                    : probeState === 'loading'
                      ? 'Checking backend services...'
                      : 'Static Docs Mode (Start backend for live telemetry)'}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                {[
                  { label: 'PostgreSQL', ok: readiness?.checks?.database },
                  { label: 'Redis Cache', ok: readiness?.checks?.redis === 'connected' },
                  { label: 'XGBoost (3)', ok: readiness?.checks?.ml_model_loaded },
                  { label: 'RAG + PDF', ok: readiness?.checks?.clinical_rag_loaded && readiness?.checks?.pdf_engine_ready },
                ].map((svc) => (
                  <div
                    key={svc.label}
                    className="flex items-center justify-between rounded-lg bg-white/5 px-2.5 py-1.5 border border-white/10"
                  >
                    <span className="text-slate-300">{svc.label}</span>
                    <span className={svc.ok ? 'text-emerald-300 font-semibold' : 'text-slate-400'}>
                      {svc.ok ? 'READY' : '—'}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* KPI Stat Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
            {[
              { icon: Database, label: isBn ? 'DGDA ড্রাগ ক্যাটালগ' : 'DGDA Drug Catalog', value: '408 Verified', to: '/drug-interactions' },
              { icon: GitBranch, label: isBn ? 'নলেজ গ্রাফ' : 'Knowledge Graph', value: '26 Classes · 16 Rules', to: '/risk-analysis' },
              { icon: ShieldCheck, label: isBn ? 'ইন্টারঅ্যাকশন ম্যাট্রিক্স' : 'Interaction Matrix', value: '19 Curated Pairs', to: '/drug-interactions' },
              { icon: BookOpen, label: isBn ? 'ক্লিনিক্যাল এভিডেন্স' : 'Clinical Evidence', value: '4 Indexed Guides', to: '/reports' },
            ].map((stat) => (
              <Link
                key={stat.label}
                to={stat.to}
                className="group rounded-xl border border-white/15 bg-white/5 px-4 py-3 backdrop-blur-sm hover:bg-white/10 hover:border-[#18D6CF]/50 transition-all"
              >
                <div className="flex items-center justify-between gap-2 text-xs text-[#7CF7F1]">
                  <span className="flex items-center gap-2">
                    <stat.icon className="h-3.5 w-3.5" />
                    <span>{stat.label}</span>
                  </span>
                  <ArrowUpRight className="h-3.5 w-3.5 opacity-60 group-hover:opacity-100 group-hover:translate-x-0.5 transition-all" />
                </div>
                <div className="mt-1 text-lg font-bold text-white">{stat.value}</div>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* Sticky Sub-Navigation Anchor Bar */}
      <div className="sticky top-0 z-30 flex items-center justify-between gap-2 overflow-x-auto rounded-xl border border-border bg-card/95 p-2 backdrop-blur shadow-sm">
        <div className="flex items-center gap-1 text-xs font-semibold">
          <a
            href="#benchmarks"
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-foreground hover:bg-muted hover:text-primary transition-colors whitespace-nowrap"
          >
            <TrendingDown className="h-3.5 w-3.5 text-emerald-500" />
            <span>{isBn ? '১. বেঞ্চমার্ক' : '1. Risk Benchmarks'}</span>
          </a>
          <a
            href="#safeguards"
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-foreground hover:bg-muted hover:text-primary transition-colors whitespace-nowrap"
          >
            <ShieldCheck className="h-3.5 w-3.5 text-primary" />
            <span>{isBn ? '২. ৫-ডোমেইন সেফগার্ড' : '2. 5-Domain Safeguards'}</span>
          </a>
          <a
            href="#architecture"
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-foreground hover:bg-muted hover:text-primary transition-colors whitespace-nowrap"
          >
            <Cpu className="h-3.5 w-3.5 text-indigo-500" />
            <span>{isBn ? '৩. আর্কিটেকচার' : '3. Architecture'}</span>
          </a>
          <a
            href="#api-contract"
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-foreground hover:bg-muted hover:text-primary transition-colors whitespace-nowrap"
          >
            <FileCode2 className="h-3.5 w-3.5 text-teal-500" />
            <span>{isBn ? '৪. API কন্ট্র্যাক্ট' : '4. API Contract'}</span>
          </a>
          <a
            href="#cli-eval"
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-foreground hover:bg-muted hover:text-primary transition-colors whitespace-nowrap"
          >
            <FlaskConical className="h-3.5 w-3.5 text-amber-500" />
            <span>{isBn ? '৫. টেস্ট স্যুট' : '5. CLI Test Suite'}</span>
          </a>
        </div>

        <a
          href={`${API_BASE_URL}/docs`}
          target="_blank"
          rel="noreferrer"
          className="hidden sm:inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline shrink-0 px-2"
        >
          <span>Open Swagger</span>
          <ExternalLink className="h-3 w-3" />
        </a>
      </div>

      {/* Main Documentation Body */}
      <div className="space-y-12">
        {/* Section 1: Validated Risk Reduction */}
        <section id="benchmarks" className="scroll-mt-24 space-y-5">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <Badge variant="outline" className="mb-2 border-emerald-500/40 text-emerald-600 dark:text-emerald-400">
                {isBn ? 'লাইভ ইঞ্জিন ভ্যালিডেশন' : 'Core Challenge Deliverable'}
              </Badge>
              <h2 className="text-2xl font-bold flex items-center gap-2 text-foreground">
                <Activity className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
                <span>
                  {isBn
                    ? 'যাচাইকৃত ঝুঁকি হ্রাস (সেফগার্ডের আগে বমান পরে)'
                    : 'Validated Risk Reduction (Before vs. After Safeguards)'}
                </span>
              </h2>
              <p className="text-xs sm:text-sm text-muted-foreground mt-1 max-w-3xl">
                {isBn
                  ? 'যেকোনো বেঞ্চমার্ক কার্ড বা সারিতে ক্লিক করলে সরাসরি লাইভ অ্যানালাইজারে সেই কেসটি রান হয়ে যাবে।'
                  : 'Click any benchmark card or scenario row below to launch and execute that exact golden case live inside the Analyzer.'}
              </p>
            </div>
          </div>

          {/* Clickable Visual Delta Cards for Top 3 Interventions */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {RISK_REDUCTION_BENCHMARKS.slice(0, 3).map((row) => (
              <Link
                key={`card-${row.id}`}
                to={`/analyze?scenario=${row.scenarioParam}`}
                className="group block"
              >
                <Card className="h-full border-border/80 shadow-sm group-hover:border-primary group-hover:shadow-md transition-all">
                  <CardContent className="p-4 space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold font-mono text-muted-foreground group-hover:text-primary">
                        {row.id}
                      </span>
                      <Badge className="bg-emerald-600/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30 font-bold">
                        {row.reduction}
                      </Badge>
                    </div>
                    <div className="text-sm font-semibold text-foreground leading-snug">{row.substitution}</div>
                    <div className="space-y-1.5 text-[11px]">
                      <div className="flex justify-between">
                        <span className="text-rose-600 dark:text-rose-400 font-medium">Baseline</span>
                        <span className="font-mono font-bold text-rose-600 dark:text-rose-400">{row.baselineScore}%</span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                        <div className="h-full rounded-full bg-rose-500" style={{ width: `${row.baselineScore}%` }} />
                      </div>
                      <div className="flex justify-between pt-1">
                        <span className="text-emerald-700 dark:text-emerald-300 font-medium">Post-Safeguard</span>
                        <span className="font-mono font-bold text-emerald-700 dark:text-emerald-300">{row.postScore}%</span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                        <div className="h-full rounded-full bg-emerald-500" style={{ width: `${row.postScore}%` }} />
                      </div>
                    </div>
                    <div className="pt-1 flex items-center justify-end gap-1 text-[11px] font-semibold text-primary">
                      <Play className="h-3 w-3 fill-current" />
                      <span>Run in Live Analyzer</span>
                      <ArrowRight className="h-3 w-3 group-hover:translate-x-0.5 transition-transform" />
                    </div>
                  </CardContent>
                </Card>
              </Link>
            ))}
          </div>

          <Card className="border-border/80 shadow-sm overflow-hidden">
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs sm:text-sm">
                  <thead className="bg-muted/60 text-xs uppercase tracking-wider text-muted-foreground border-b border-border">
                    <tr>
                      <th className="px-4 py-3">Benchmark Scenario</th>
                      <th className="px-4 py-3">Clinical Hazard Caught & Substitution</th>
                      <th className="px-4 py-3">Baseline Risk</th>
                      <th className="px-4 py-3">Post-Safeguard</th>
                      <th className="px-4 py-3">Risk Reduction</th>
                      <th className="px-4 py-3 text-right">Live Demo</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {RISK_REDUCTION_BENCHMARKS.map((row) => (
                      <tr key={row.id} className="hover:bg-muted/35 transition-colors">
                        <td className="px-4 py-3.5 font-semibold text-foreground">
                          <Link
                            to={`/analyze?scenario=${row.scenarioParam}`}
                            className="hover:text-primary hover:underline"
                          >
                            {row.scenario}
                          </Link>
                        </td>
                        <td className="px-4 py-3.5 text-muted-foreground">
                          <div>{row.hazard}</div>
                          <div className="text-[11px] font-semibold text-primary mt-0.5">
                            {row.substitution}
                          </div>
                        </td>
                        <td className="px-4 py-3.5 font-mono text-xs text-rose-600 dark:text-rose-400">
                          {row.baseline}
                        </td>
                        <td className="px-4 py-3.5 font-mono text-xs text-emerald-700 dark:text-emerald-300">
                          {row.postSafeguard}
                        </td>
                        <td className="px-4 py-3.5">
                          <Badge
                            className={
                              row.statusTone === 'success'
                                ? 'bg-emerald-600/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30'
                                : 'bg-teal-600/15 text-teal-700 dark:text-teal-300 border-teal-500/30'
                            }
                          >
                            {row.reduction}
                          </Badge>
                        </td>
                        <td className="px-4 py-3.5 text-right">
                          <Button asChild size="sm" variant="ghost" className="h-7 text-xs font-semibold text-primary">
                            <Link to={`/analyze?scenario=${row.scenarioParam}`}>
                              <span>Run</span>
                              <ArrowRight className="h-3 w-3 ml-1" />
                            </Link>
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </section>

        {/* Section 2: 5-Domain Deterministic Clinical Safeguards */}
        <section id="safeguards" className="scroll-mt-24 space-y-5">
          <div>
            <Badge variant="outline" className="mb-2 border-primary/40 text-primary">
              {isBn ? '৫-ডোমেইন ক্লিনিক্যাল সেফগার্ড' : 'Deterministic Clinical Logic'}
            </Badge>
            <h2 className="text-2xl font-bold flex items-center gap-2 text-foreground">
              <ShieldCheck className="h-5 w-5 text-primary" />
              <span>
                {isBn
                  ? '৫টি মৌলিক ডোমেইনে ডিটারমিনিস্টিক পেশেন্ট সেফটি গার্ডরেল'
                  : '5-Domain Deterministic Clinical Safety Guardrails'}
              </span>
            </h2>
            <p className="text-xs sm:text-sm text-muted-foreground mt-1 max-w-3xl">
              {isBn
                ? 'ব্ল্যাক-বক্স এআই ভুল এড়াতে ব্যাকএন্ডের `ClinicalGuardrailService` ডিটারমিনিস্টিক অ্যালগরিদমে এই ৫টি ডোমেইন নিশ্চিত করে।'
                : 'To prevent black-box AI hallucinations, `ClinicalGuardrailService` applies deterministic rule validation across these 5 vital safety domains.'}
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <Card className="border-border/80 shadow-sm">
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 text-rose-500" />
                  <span>1. Allergy Cross-Reactivity</span>
                </CardTitle>
                <CardDescription className="text-xs">
                  Penicillin <ArrowRight className="inline h-3 w-3" /> Cephalosporin (1st/2nd Gen) & Sulfa cross-sensitivity
                </CardDescription>
              </CardHeader>
              <CardContent className="text-xs space-y-2 text-muted-foreground">
                <p>
                  Detects beta-lactam side-chain allergen overlaps (e.g. Amoxicillin allergy with Cephradine or Cefuroxime).
                </p>
                <Badge variant="secondary" className="font-mono text-[10px]">
                  ALLERGY_CROSS_REACTIVITY
                </Badge>
              </CardContent>
            </Card>

            <Card className="border-border/80 shadow-sm">
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2">
                  <Activity className="h-4 w-4 text-amber-500" />
                  <span>2. Renal Safety & eGFR Dosing</span>
                </CardTitle>
                <CardDescription className="text-xs">
                  CKD Stage 3b-5 eGFR thresholds & Metformin/NSAID Deprescribing
                </CardDescription>
              </CardHeader>
              <CardContent className="text-xs space-y-2 text-muted-foreground">
                <p>
                  Flags Metformin at eGFR &lt;30 mL/min (Lactic Acidosis), Ketorolac &gt;5d course, and Spironolactone hyperkalemia risk.
                </p>
                <Badge variant="secondary" className="font-mono text-[10px]">
                  RENAL_IMPAIRMENT_CONTRAINDICATION
                </Badge>
              </CardContent>
            </Card>

            <Card className="border-border/80 shadow-sm">
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2">
                  <HeartPulse className="h-4 w-4 text-emerald-500" />
                  <span>3. Hepatic Safety & Ceiling Limits</span>
                </CardTitle>
                <CardDescription className="text-xs">
                  Paracetamol 4g/day toxicity & Methotrexate/Statin liver monitoring
                </CardDescription>
              </CardHeader>
              <CardContent className="text-xs space-y-2 text-muted-foreground">
                <p>
                  Monitors cumulative Paracetamol intake across multiple brand combinations to prevent acute liver failure.
                </p>
                <Badge variant="secondary" className="font-mono text-[10px]">
                  HEPATIC_CEILING_LIMIT
                </Badge>
              </CardContent>
            </Card>

            <Card className="border-border/80 shadow-sm">
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2">
                  <Lock className="h-4 w-4 text-purple-500" />
                  <span>4. Pregnancy & Teratogenicity</span>
                </CardTitle>
                <CardDescription className="text-xs">
                  FDA Category D/X & Teratogenic Drug Contraindications
                </CardDescription>
              </CardHeader>
              <CardContent className="text-xs space-y-2 text-muted-foreground">
                <p>
                  Blocks ACEi/ARB (Losartan, Ramipril), Statins, and Misoprostol during pregnancy with safer alternatives (Methyldopa, Labetalol).
                </p>
                <Badge variant="secondary" className="font-mono text-[10px]">
                  TERATOGENIC_PREGNANCY_RISK
                </Badge>
              </CardContent>
            </Card>

            <Card className="border-border/80 shadow-sm md:col-span-2 lg:col-span-2">
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2">
                  <Baby className="h-4 w-4 text-blue-500" />
                  <span>5. Pediatric Weight-Based Dosing & Reye's Syndrome</span>
                </CardTitle>
                <CardDescription className="text-xs">
                  Age &lt; 12 weight-proportional mg/kg/day dosing & Aspirin Reye Syndrome prohibition
                </CardDescription>
              </CardHeader>
              <CardContent className="text-xs space-y-2 text-muted-foreground">
                <p>
                  Automatically calculates precise mg/kg/day ceilings for pediatric syrup suspensions (e.g. Paracetamol 60mg/kg/day) and strictly prohibits Aspirin in viral fever due to fatal Reye syndrome risk.
                </p>
                <Badge variant="secondary" className="font-mono text-[10px]">
                  PEDIATRIC_REYES_SYNDROME_FATAL
                </Badge>
              </CardContent>
            </Card>
          </div>
        </section>

        {/* Section 3: Neuro-Symbolic Architecture */}
        <section id="architecture" className="scroll-mt-24 space-y-5">
          <div>
            <Badge variant="outline" className="mb-2 border-indigo-500/40 text-indigo-600 dark:text-indigo-400">
              {isBn ? 'নিউরো-সিম্বলিক আর্কিটেকচার' : 'System Architecture'}
            </Badge>
            <h2 className="text-2xl font-bold flex items-center gap-2 text-foreground">
              <Cpu className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              <span>
                {isBn
                  ? 'নিউরো-সিম্বলিক এআই এবং ৮-ধাপের সিডিএসএস প্রসেসিং পাইপলাইন'
                  : 'Neuro-Symbolic AI & 8-Stage CDSS Processing Architecture'}
              </span>
            </h2>
            <p className="text-xs sm:text-sm text-muted-foreground mt-1 max-w-3xl">
              {isBn
                ? 'গভীর নিউরাল নেটওয়ার্ক (Vision LLM & XGBoost) এবং ডিটারমিনিস্টিক সিম্বলিক নলেজ গ্রাফের সমন্বয়ে গঠিত।'
                : 'Combines deep perception (Vision LLM OCR) and tabular prediction (XGBoost) with deterministic symbolic medical knowledge graphs.'}
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card className="border-border/80 shadow-sm">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-bold flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-amber-500" />
                  <span>Layer 1: Resilient Vision LLM</span>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs space-y-2 text-muted-foreground">
                <p>
                  Multimodal vision extraction with strong-only cascading fallback across Gemini 2.5 Flash, Gemini Pro, and OpenRouter Vision models.
                </p>
                <div className="rounded bg-muted/60 p-2 font-mono text-[10px]">
                  ResilientExtractor <ArrowRight className="inline h-3 w-3" /> Schema-Guided JSON
                </div>
              </CardContent>
            </Card>

            <Card className="border-border/80 shadow-sm">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-bold flex items-center gap-2">
                  <Database className="h-4 w-4 text-primary" />
                  <span>Layer 2: DGDA Grounding (408 Drugs)</span>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs space-y-2 text-muted-foreground">
                <p>
                  O(1) in-memory index maps extracted brand names to 408 official DGDA drugs and generic active ingredients with normalization confidence.
                </p>
                <div className="rounded bg-muted/60 p-2 font-mono text-[10px]">
                  bd_drugs_data.py <ArrowRight className="inline h-3 w-3" /> Exact & Token Matching
                </div>
              </CardContent>
            </Card>

            <Card className="border-border/80 shadow-sm">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-bold flex items-center gap-2">
                  <Brain className="h-4 w-4 text-purple-500" />
                  <span>Layer 3: XGBoost ML + SHAP</span>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs space-y-2 text-muted-foreground">
                <p>
                  Multi-output XGBoost models compute adverse event probabilities, explained visually with organ-filterable SHAP waterfall feature attributions.
                </p>
                <div className="rounded bg-muted/60 p-2 font-mono text-[10px]">
                  XGBoost Classifier <ArrowRight className="inline h-3 w-3" /> SHAP Feature Impact
                </div>
              </CardContent>
            </Card>
          </div>
        </section>

        {/* Section 4: Live REST API Contract & Swagger */}
        <section id="api-contract" className="scroll-mt-24 space-y-5">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <Badge variant="outline" className="mb-2 border-teal-500/40 text-teal-600 dark:text-teal-400">
                {isBn ? 'REST API নির্দেশিকা' : 'FastAPI OpenAPI Specs'}
              </Badge>
              <h2 className="text-2xl font-bold flex items-center gap-2 text-foreground">
                <FileCode2 className="h-5 w-5 text-teal-600 dark:text-teal-400" />
                <span>
                  {isBn
                    ? 'লাইভ REST API এন্ডপয়েন্ট ও Swagger নির্দেশিকা'
                    : 'Live REST API Endpoints & Swagger Specifications'}
                </span>
              </h2>
              <p className="text-xs sm:text-sm text-muted-foreground mt-1 max-w-3xl">
                {isBn
                  ? 'নিচের যেকোনো এন্ডপয়েন্টে ক্লিক করে ইন্টারঅ্যাক্টিভ Swagger UI-তে টেস্ট করতে পারেন।'
                  : 'Filter and inspect official FastAPI endpoints. Click any Swagger link to test live requests directly in your browser.'}
              </p>
            </div>

            <div className="flex items-center gap-2">
              <div className="relative">
                <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
                <Input
                  type="text"
                  placeholder={isBn ? 'এন্ডপয়েন্ট খুঁজুন...' : 'Search endpoints...'}
                  value={endpointQuery}
                  onChange={(e) => setEndpointQuery(e.target.value)}
                  className="h-8.5 w-48 sm:w-64 pl-8 text-xs"
                />
              </div>

              <div className="flex items-center rounded-lg border border-border bg-muted p-0.5 text-xs font-semibold">
                {(['ALL', 'GET', 'POST'] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setMethodFilter(m)}
                    className={`rounded-md px-2.5 py-1 transition-colors ${
                      methodFilter === m ? 'bg-card text-foreground shadow-xs' : 'text-muted-foreground hover:text-foreground'
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3">
            {filteredEndpoints.map((ep) => (
              <Card key={ep.path} className="border-border/80 shadow-sm hover:border-primary/50 transition-colors">
                <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge
                        className={
                          ep.method === 'GET'
                            ? 'bg-blue-500/15 text-blue-700 dark:text-blue-300 border-blue-500/30 font-mono font-bold'
                            : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30 font-mono font-bold'
                        }
                      >
                        {ep.method}
                      </Badge>
                      <span className="font-mono text-xs font-bold text-foreground truncate">{ep.path}</span>
                      <Badge variant="secondary" className="text-[10px] font-semibold">
                        {ep.tag}
                      </Badge>
                      <Badge variant="outline" className="text-[10px] text-muted-foreground">
                        Auth: {ep.auth}
                      </Badge>
                    </div>
                    <p className="text-xs text-muted-foreground leading-relaxed">
                      {isBn ? ep.summaryBn : ep.summary}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <a
                      href={ep.liveHref}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 rounded-lg border border-border bg-muted/60 px-2.5 py-1.5 text-xs font-semibold text-foreground hover:bg-muted hover:text-primary transition-colors"
                    >
                      <span>Swagger</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                    <Button asChild size="sm" variant="outline" className="h-7 text-xs font-semibold">
                      <Link to={ep.appRoute}>
                        <span>{ep.appRouteLabel}</span>
                        <ArrowRight className="h-3 w-3 ml-1" />
                      </Link>
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>

        {/* Section 5: CLI Test Suite & Verification */}
        <section id="cli-eval" className="scroll-mt-24 space-y-5">
          <div>
            <Badge variant="outline" className="mb-2 border-amber-500/40 text-amber-600 dark:text-amber-400">
              {isBn ? 'অটোমেটেড টেস্ট ভেরিফিকেশন' : 'Automated Verification'}
            </Badge>
            <h2 className="text-2xl font-bold flex items-center gap-2 text-foreground">
              <FlaskConical className="h-5 w-5 text-amber-600 dark:text-amber-400" />
              <span>
                {isBn
                  ? 'কমান্ড লাইন টেস্ট স্যুট ও ১০০% পাস রিপোর্ট'
                  : 'Automated Test Suite & Verification Commands'}
              </span>
            </h2>
            <p className="text-xs sm:text-sm text-muted-foreground mt-1 max-w-3xl">
              {isBn
                ? 'আইআইওটি, এআই ভিশন এবং সিডিএসএস ব্যাকএন্ডের ১০৭/১০৭টি টেস্ট কেস সম্পূর্ণ গ্রিন ও পাস করেছে।'
                : 'Copy and execute these exact command-line test suites to verify AI Vision OCR, Clinical Guardrails, and FastAPI API routes (107/107 passed).'
              }
            </p>
          </div>

          <Card className="border-border/80 bg-slate-950 text-slate-100 shadow-md">
            <CardHeader className="pb-3 border-b border-slate-800">
              <div className="flex items-center justify-between">
                <CardTitle className="text-sm font-mono text-emerald-400 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4" />
                  <span>107 / 107 Passed · 0 Warnings</span>
                </CardTitle>
                <button
                  type="button"
                  onClick={handleCopyCommands}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-semibold text-slate-200 hover:bg-slate-800 transition-colors"
                >
                  {copiedCmd ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-emerald-400" />
                      <span className="text-emerald-400">Copied!</span>
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      <span>Copy Commands</span>
                    </>
                  )}
                </button>
              </div>
            </CardHeader>
            <CardContent className="p-4 font-mono text-xs space-y-3">
              <div className="space-y-1">
                <div className="text-slate-400"># 1. Run AI Engine Vision OCR Unit Tests (18 test cases)</div>
                <div className="text-amber-300 font-bold">pytest ai_engine/tests/</div>
              </div>
              <div className="space-y-1">
                <div className="text-slate-400"># 2. Run FastAPI Backend & Guardrail Tests (52 test cases)</div>
                <div className="text-amber-300 font-bold">pytest backend/tests/</div>
              </div>
              <div className="space-y-1">
                <div className="text-slate-400"># 3. Run Frontend Vitest UI Test Suite (37 test cases)</div>
                <div className="text-amber-300 font-bold">npm test</div>
              </div>
            </CardContent>
          </Card>

          {/* Medical Safety Footer Banner */}
          <Card className="border-amber-500/30 bg-amber-500/5 dark:bg-amber-500/10 shadow-xs">
            <CardContent className="p-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs">
              <div className="space-y-1">
                <div className="flex items-center gap-1.5 font-bold text-amber-800 dark:text-amber-300">
                  <ShieldAlert className="h-4 w-4" />
                  <span>Clinical Decision Support System (CDSS) Advisory Notice</span>
                </div>
                <p className="text-muted-foreground">{MEDICAL_SAFETY_DISCLAIMER}</p>
              </div>
              <a
                href={GITHUB_REPO}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 shrink-0 rounded-lg border border-border bg-card px-3 py-1.5 font-semibold text-foreground hover:border-primary transition-colors"
              >
                <span>GitHub Repository</span>
                <ExternalLink className="h-3.5 w-3.5 text-primary" />
              </a>
            </CardContent>
          </Card>
        </section>
      </div>
    </div>
  );
};
