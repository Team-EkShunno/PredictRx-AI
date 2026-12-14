import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Activity,
  ArrowLeft,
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
  Moon,
  Play,
  QrCode,
  RefreshCw,
  Search,
  Server,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Sun,
  TrendingDown,
} from 'lucide-react';
import { BrandMark } from '@/components/common/BrandMark';
import { LanguageToggle } from '@/components/layout/LanguageToggle';
import { useTheme } from '@/app/providers/ThemeProvider';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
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
    substitution: 'Oral Diclofenac -> Topical / Paracetamol',
    statusTone: 'success',
  },
  {
    id: 'GOLDEN_03',
    scenarioParam: 'GOLDEN_03_PEDIATRIC_ASPIRIN',
    scenario: 'GOLDEN_03 — Pediatric Aspirin (Age 8, 24 kg)',
    hazard: "Pediatric Aspirin Reye's Syndrome contraindication in viral fever",
    baseline: '25.4% (MODERATE · 2 alerts)',
    baselineScore: 25.4,
    postSafeguard: '17.3% (LOW · 1 alert)',
    postScore: 17.3,
    reduction: '-8.1 pp',
    substitution: 'Aspirin -> Paracetamol Suspension',
    statusTone: 'success',
  },
  {
    id: 'GOLDEN_04',
    scenarioParam: 'GOLDEN_04_PORAG_DLB',
    scenario: 'GOLDEN_04 — Healthy Control Baseline (Age 28)',
    hazard: 'Safe outpatient prescription specificity verification',
    baseline: '22.2% (LOW · 0 interactions · 0 alerts)',
    baselineScore: 22.2,
    postSafeguard: '22.2% (LOW · 0 interactions · 0 alerts)',
    postScore: 22.2,
    reduction: '0% false positives',
    substitution: 'No false intervention',
    statusTone: 'info',
  },
  {
    id: 'GOLDEN_05',
    scenarioParam: 'GOLDEN_05_ABDUR_RAHMAN_CKD4',
    scenario: 'GOLDEN_05 — CKD Stage 4 + Metformin (eGFR 24)',
    hazard: 'Metformin lactic acidosis contraindication (eGFR < 30 threshold)',
    baseline: '74.5% (CRITICAL baseline CKD)',
    baselineScore: 74.5,
    postSafeguard: '74.5% (CRITICAL baseline CKD)',
    postScore: 74.5,
    reduction: 'Contraindication cleared',
    substitution: 'Metformin -> Linagliptin',
    statusTone: 'success',
  },
];

const SAFEGUARD_DOMAINS = [
  {
    icon: ShieldAlert,
    badge: 'Immunologic',
    title: '1. Allergy & Cross-Reactivity Guard',
    titleBn: '১. অ্যালার্জি ও ক্রস-রিঅ্যাক্টিভিটি গার্ড',
    detail:
      'Matches direct allergies and cross-reactive drug families (Penicillin <-> Cephalosporin caution, Sulfa, NSAIDs, Macrolides) while filtering non-allergy placeholders such as NKDA or None.',
    source: 'backend/app/services/clinical_guardrail_service.py',
    appRoute: '/analyze',
  },
  {
    icon: HeartPulse,
    badge: 'Nephrology',
    title: '2. Renal Impairment Guard (CKD / eGFR / Creatinine)',
    titleBn: '২. কিডনি সুরক্ষা গার্ড (CKD / eGFR)',
    detail:
      'Blocks nephrotoxic NSAIDs (Ketorolac, Diclofenac, Etoricoxib), enforces Metformin cutoff at eGFR < 30, detects ACEi/ARB + Spironolactone hyperkalemia, and flags renally cleared agents.',
    source: 'backend/app/services/clinical_guardrail_service.py',
    appRoute: '/analyze?scenario=GOLDEN_01_CKD_KETOROLAC',
  },
  {
    icon: FlaskConical,
    badge: 'Hepatology & Dose',
    title: '3. Hepatic & Dose Ceiling Guard',
    titleBn: '৩. লিভার ও সর্বোচ্চ ডোজ সীমা গার্ড',
    detail:
      'Monitors statin hepatotoxicity (Atorvastatin, Rosuvastatin) with elevated ALT/AST and enforces cumulative Paracetamol daily dosing and 5-day Ketorolac ceilings.',
    source: 'backend/app/services/clinical_guardrail_service.py',
    appRoute: '/risk-analysis',
  },
  {
    icon: ShieldCheck,
    badge: 'Maternal',
    title: '4. Pregnancy Teratogenicity Guard',
    titleBn: '৪. গর্ভাবস্থায় টেরাটোজেনিসিটি গার্ড',
    detail:
      'Blocks high-risk teratogens (Ramipril, Losartan, Olmesartan, Warfarin, Methotrexate, Atorvastatin, Doxycycline, Isotretinoin) whenever pregnancy context is active.',
    source: 'backend/app/services/clinical_guardrail_service.py',
    appRoute: '/drug-interactions',
  },
  {
    icon: Baby,
    badge: 'Pediatrics',
    title: '5. Pediatric Safety & Weight-Based Dosing',
    titleBn: '৫. শিশু নিরাপত্তা ও ওজন-ভিত্তিক ডোজ',
    detail:
      "Blocks Salicylates/Aspirin in patients < 16 years (Reye's Syndrome) and calculates mg/kg/day ceilings (60 mg/kg/day Paracetamol) to catch adult-strength pediatric errors.",
    source: 'backend/app/services/clinical_guardrail_service.py',
    appRoute: '/analyze?scenario=GOLDEN_03_PEDIATRIC_ASPIRIN',
  },
];

const NEURO_SYMBOLIC_PILLARS = [
  {
    icon: Brain,
    tag: 'Predictive ML',
    title: 'Multi-Output XGBoost Engine',
    summary: 'Calibrated overall, AKI, GI bleed & cardiovascular risk forecasting from longitudinal labs and drug exposure.',
    to: '/risk-analysis',
    cta: 'Open SHAP Risk Analyzer',
  },
  {
    icon: GitBranch,
    tag: 'Knowledge Graphs',
    title: 'DGDA + Pharmacological Rule Graph',
    summary: '409 Bangladesh DGDA brands normalized into 26 drug classes, 16 class interaction rules, and 19 matrix pairs.',
    to: '/drug-interactions',
    cta: 'Open Interaction Screener',
  },
  {
    icon: Sparkles,
    tag: 'Explainability (XAI)',
    title: 'SHAP + Guideline Attribution',
    summary: 'Per-prediction SHAP feature weights separating risk-amplifying drivers from protective baseline biomarkers.',
    to: '/clinical-knowledge',
    cta: 'Open Clinical Knowledge',
  },
];

const PIPELINE_STAGES = [
  { step: '01', title: 'Secure Upload & Image Guard', detail: '<=10 MB cap, MIME validation, decompression-bomb pixel bounds', to: '/analyze' },
  { step: '02', title: 'Adaptive Multi-View Vision OCR', detail: '3-pass OpenCV CLAHE + deskew voting on low-legibility Rx', to: '/analyze' },
  { step: '03', title: 'Two-Stage DGDA Grounding', detail: '409 verified BD drugs; unmatched entries flagged as Unverified', to: '/drug-interactions' },
  { step: '04', title: 'Clinical Knowledge Graph', detail: '26 pharmacological classes · 16 rules · 19 matrix pairs', to: '/drug-interactions' },
  { step: '05', title: '5-Domain Deterministic Guardrails', detail: 'Allergy, Renal, Hepatic, Pregnancy & Pediatric dose ceilings', to: '/analyze?scenario=GOLDEN_01_CKD_KETOROLAC' },
  { step: '06', title: 'Multi-Output XGBoost Risk', detail: 'Overall complication, AKI, GI bleeding & CV risk estimation', to: '/risk-analysis' },
  { step: '07', title: 'SHAP XAI & Safer Alternatives', detail: 'Ranked factor impact + renal/pediatric-sparing substitutions', to: '/risk-analysis' },
  { step: '08', title: 'HITL Sign-Off & QR PDF', detail: 'Clinician review audit log + offline QR-verified A4 report', to: '/prescriptions' },
];

const API_ENDPOINTS: EndpointSpec[] = [
  {
    method: 'POST',
    path: '/api/v1/auth/register',
    auth: 'Public',
    tag: 'Auth',
    liveHref: `${API_BASE_URL}/docs#/Authentication`,
    appRoute: '/login',
    appRouteLabel: 'Sign In / Register',
    summary: 'Register a clinician or pharmacist account and issue JWT credentials.',
    summaryBn: 'চিকিৎসক বা ফার্মাসিস্ট অ্যাকাউন্ট নিবন্ধন ও JWT টোকেন ইস্যু।',
  },
  {
    method: 'POST',
    path: '/api/v1/auth/login',
    auth: 'Public',
    tag: 'Auth',
    liveHref: `${API_BASE_URL}/docs#/Authentication`,
    appRoute: '/login',
    appRouteLabel: 'Open Auth',
    summary: 'Authenticate existing clinician session with rate-limited verification.',
    summaryBn: 'লগইন প্রমাণীকরণ ও রেট-লিমিটেড সেশন তৈরি।',
  },
  {
    method: 'POST',
    path: '/api/v1/predict-rx/analyze',
    auth: 'Optional / JWT',
    tag: 'Audit',
    liveHref: `${API_BASE_URL}/docs#/PredictRx%20Analysis`,
    appRoute: '/analyze',
    appRouteLabel: 'Open Analyzer',
    summary: 'Run 8-stage neuro-symbolic prescription OCR, DGDA grounding, DDI, XGBoost + SHAP audit.',
    summaryBn: '৮-ধাপের ওসিআর, DGDA যাচাই, DDI, XGBoost এবং SHAP বিশ্লেষণ।',
  },
  {
    method: 'POST',
    path: '/api/v1/predict-rx/prescriptions/{id}/review',
    auth: 'JWT Clinician',
    tag: 'HITL',
    liveHref: `${API_BASE_URL}/docs#/PredictRx%20Analysis`,
    appRoute: '/prescriptions',
    appRouteLabel: 'View Records',
    summary: 'Record Human-in-the-Loop sign-off (APPROVED, MODIFIED, REJECTED) to immutable audit log.',
    summaryBn: 'চিকিৎসকের চূড়ান্ত অনুমোদন ও অপরিবর্তনীয় অডিট লগ সংরক্ষণ।',
  },
  {
    method: 'GET',
    path: '/api/v1/reports/{id}',
    auth: 'Optional / JWT',
    tag: 'Reports',
    liveHref: `${API_BASE_URL}/docs#/Clinical%20Reports`,
    appRoute: '/prescriptions',
    appRouteLabel: 'Browse Reports',
    summary: 'Resolve stored clinical audit report by Prescription UUID, Analysis UUID, or Rx number.',
    summaryBn: 'প্রেসক্রিপশন বা বিশ্লেষণ আইডি দিয়ে সংরক্ষিত ক্লিনিক্যাল রিপোর্ট লোড।',
  },
  {
    method: 'GET',
    path: '/api/v1/reports/{id}/pdf',
    auth: 'Optional / JWT',
    tag: 'QR PDF',
    liveHref: `${API_BASE_URL}/docs#/Clinical%20Reports`,
    appRoute: '/prescriptions',
    appRouteLabel: 'Export QR PDF',
    summary: 'Generate single-page bilingual A4 Clinical Audit PDF with offline verification QR code.',
    summaryBn: 'ভেরিফিকেশন QR কোডসহ এক-পৃষ্ঠার দ্বিভাষিক A4 ক্লিনিক্যাল PDF রিপোর্ট তৈরি।',
  },
  {
    method: 'GET',
    path: '/api/v1/clinical-knowledge/search',
    auth: 'Public',
    tag: 'Knowledge',
    liveHref: `${API_BASE_URL}/api/v1/clinical-knowledge/search?q=ketorolac`,
    appRoute: '/clinical-knowledge',
    appRouteLabel: 'Search Knowledge',
    summary: 'Search indexed KDIGO, BNF, ADA, and DGDA clinical evidence guidelines.',
    summaryBn: 'KDIGO, BNF, ADA ও DGDA ক্লিনিক্যাল গাইডলাইন অনুসন্ধান।',
  },
  {
    method: 'GET',
    path: '/ready',
    auth: 'Public',
    tag: 'Health',
    liveHref: `${API_BASE_URL}/ready`,
    appRoute: '/dashboard',
    appRouteLabel: 'System Dashboard',
    summary: 'Live readiness probe verifying PostgreSQL, Redis, DGDA catalog, RAG, XGBoost, WeasyPrint & OpenCV.',
    summaryBn: 'PostgreSQL, Redis, DGDA, RAG, XGBoost ও WeasyPrint স্ট্যাটাস যাচাই।',
  },
];

const CLINICAL_STANDARDS = [
  { name: 'KDIGO 2024', scope: 'CKD & Nephrotoxicity' },
  { name: 'BNF 86', scope: 'Formulary & Interactions' },
  { name: 'ADA 2025', scope: 'Glycemic & Renal Thresholds' },
  { name: 'AGS Beers', scope: 'Geriatric Safety' },
  { name: 'DGDA BD', scope: 'National Formulary Grounding' },
];

export const DocsPage: React.FC = () => {
  const { i18n } = useTranslation();
  const { theme, setTheme } = useTheme();
  const isBn = Boolean(i18n.language && i18n.language.startsWith('bn'));

  const [endpointQuery, setEndpointQuery] = useState('');
  const [methodFilter, setMethodFilter] = useState<'ALL' | 'GET' | 'POST'>('ALL');
  const [copiedCmd, setCopiedCmd] = useState(false);
  const [readiness, setReadiness] = useState<ReadinessPayload | null>(null);
  const [probeState, setProbeState] = useState<'idle' | 'loading' | 'ok' | 'offline'>('idle');

  const fetchReadiness = async () => {
    if (import.meta.env.MODE === 'test') return;
    setProbeState('loading');
    try {
      const controller = new AbortController();
      const timer = window.setTimeout(() => controller.abort(), 3500);
      const res = await fetch(`${API_BASE_URL}/ready`, { signal: controller.signal });
      window.clearTimeout(timer);
      if (!res.ok) throw new Error('Not ready');
      const data = (await res.json()) as ReadinessPayload;
      setReadiness(data);
      setProbeState(data.ready ? 'ok' : 'offline');
    } catch {
      setProbeState('offline');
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
      // Clipboard API unavailable
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F3F7FC] dark:bg-[#051320] text-[#102A43] dark:text-slate-100 scroll-smooth">
      {/* Sticky Top Header */}
      <header className="sticky top-0 z-40 border-b border-white/10 bg-[#061B2A]/95 text-white backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-4 min-w-0">
            <Link to="/" className="shrink-0">
              <BrandMark subtitle={isBn ? 'ডকুমেন্টেশন ও সেফগার্ড' : 'Documentation & Safeguards'} />
            </Link>
            <nav className="hidden lg:flex items-center gap-1 text-xs font-medium text-slate-300">
              <a href="#benchmarks" className="px-2.5 py-1.5 rounded-md hover:bg-white/5 hover:text-[#18D6CF] transition-colors">
                {isBn ? 'বেঞ্চমার্ক' : 'Benchmarks'}
              </a>
              <a href="#safeguards" className="px-2.5 py-1.5 rounded-md hover:bg-white/5 hover:text-[#18D6CF] transition-colors">
                {isBn ? 'সেফগার্ড' : 'Safeguards'}
              </a>
              <a href="#architecture" className="px-2.5 py-1.5 rounded-md hover:bg-white/5 hover:text-[#18D6CF] transition-colors">
                {isBn ? 'আর্কিটেকচার' : 'Architecture'}
              </a>
              <a href="#api-contract" className="px-2.5 py-1.5 rounded-md hover:bg-white/5 hover:text-[#18D6CF] transition-colors">
                {isBn ? 'API কন্ট্র্যাক্ট' : 'API Contract'}
              </a>
            </nav>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <a
              href={`${API_BASE_URL}/docs`}
              target="_blank"
              rel="noreferrer"
              className="hidden md:inline-flex items-center gap-1.5 rounded-full border border-[#18D6CF]/35 bg-[#18D6CF]/10 px-3 py-1.5 text-xs font-semibold text-[#7CF7F1] hover:bg-[#18D6CF]/20 transition-colors"
            >
              <span>Swagger UI</span>
              <ExternalLink className="h-3 w-3" />
            </a>
            <LanguageToggle />
            <button
              type="button"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-white/20 bg-white/10 hover:bg-white/20 transition-colors"
              aria-label="Toggle theme"
            >
              {theme === 'dark' ? (
                <Sun className="h-4 w-4 text-amber-300" />
              ) : (
                <Moon className="h-4 w-4 text-[#18D6CF]" />
              )}
            </button>
            <Button
              asChild
              size="sm"
              className="hidden sm:inline-flex h-8 rounded-full bg-gradient-to-r from-[#087F70] to-[#18D6CF] hover:opacity-95 text-[#041524] text-xs font-bold gap-1.5"
            >
              <Link to="/analyze">
                <span>{isBn ? 'অ্যানালাইজার খুলুন' : 'Open Analyzer'}</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </div>
        </div>
      </header>

      {/* Executive Hero */}
      <section className="relative overflow-hidden bg-gradient-to-br from-[#041524] via-[#073B3A] to-[#085B58] text-white py-12 sm:py-14 border-b border-white/10">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-28 -left-20 h-80 w-80 rounded-full bg-[#18D6CF]/15 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 right-0 h-96 w-96 rounded-full bg-[#18D6CF]/15 blur-3xl"
        />

        <div className="relative mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[#7CF7F1] hover:text-white transition-colors"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>{isBn ? 'হোমে ফিরে যান' : 'Back to Home'}</span>
            </Link>

            <div className="flex flex-wrap items-center gap-2">
              <a href="#architecture">
                <Badge className="bg-[#18D6CF]/15 text-[#7CF7F1] border-[#18D6CF]/35 hover:bg-[#18D6CF]/25 transition-colors cursor-pointer">
                  Predictive ML + Knowledge Graphs + Explainability
                </Badge>
              </a>
              <a href="#benchmarks">
                <Badge className="bg-emerald-500/20 text-emerald-200 border-emerald-400/35 hover:bg-emerald-500/30 transition-colors cursor-pointer">
                  Validated Risk Reduction
                </Badge>
              </a>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <div className="lg:col-span-8 space-y-3">
              <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight leading-tight">
                {isBn
                  ? 'PredictRx-AI Technical & Clinical Documentation (ডকুমেন্টেশন)'
                  : 'PredictRx-AI Technical & Clinical Documentation'}
              </h1>
              <p className="text-sm sm:text-base text-slate-200/95 leading-relaxed max-w-3xl">
                {isBn
                  ? 'বিচারক, চিকিৎসক ও ইঞ্জিনিয়ারদের জন্য যাচাইকৃত ঝুঁকি হ্রাস বেঞ্চমার্ক, ৫-ডোমেইন ক্লিনিক্যাল সেফগার্ড, নিউরো-সিম্বলিক নলেজ গ্রাফ এবং লাইভ REST API ও Swagger রেফারেন্স।'
                  : 'Judge & clinician reference portal documenting validated risk reduction benchmarks, 5-domain deterministic clinical safeguards, neuro-symbolic architecture, and live FastAPI Swagger endpoints.'}
              </p>

              {/* Quick Judge Action Strip */}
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
                  <a href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer">
                    <FileCode2 className="h-3.5 w-3.5 mr-1.5 text-[#18D6CF]" />
                    {isBn ? 'লাইভ Swagger UI খুলুন' : 'Open Live Swagger UI (/docs)'}
                    <ArrowUpRight className="h-3.5 w-3.5 ml-1" />
                  </a>
                </Button>
                <Button
                  asChild
                  size="sm"
                  variant="outline"
                  className="rounded-full border-white/25 bg-white/5 text-white hover:bg-white/15 text-xs"
                >
                  <Link to="/analyze?scenario=GOLDEN_01_CKD_KETOROLAC">
                    <Activity className="h-3.5 w-3.5 mr-1.5 text-[#18D6CF]" />
                    {isBn ? 'লাইভ প্রেসক্রিপশন ডেমো' : 'Try Live Analyzer'}
                  </Link>
                </Button>
              </div>
            </div>

            {/* Live Engine Readiness Card */}
            <div className="lg:col-span-4 rounded-2xl border border-white/15 bg-[#041524]/65 p-4 backdrop-blur-md space-y-3">
              <div className="flex items-center justify-between gap-2">
                <a
                  href={`${API_BASE_URL}/ready`}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center gap-2 text-xs font-semibold text-[#7CF7F1] hover:underline"
                >
                  <Server className="h-4 w-4" />
                  <span>{isBn ? 'লাইভ ব্যাকএন্ড স্ট্যাটাস (/ready)' : 'Live Backend Probe (/ready)'}</span>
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

          {/* Grounded Clickable Scale KPIs */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
            {[
              { icon: Database, label: isBn ? 'DGDA ড্রাগ ক্যাটালগ' : 'DGDA Drug Catalog', value: '409 Verified', to: '/drug-interactions' },
              { icon: GitBranch, label: isBn ? 'নলেজ গ্রাফ' : 'Knowledge Graph', value: '26 Classes · 16 Rules', to: '/risk-analysis' },
              { icon: ShieldCheck, label: isBn ? 'ইন্টারঅ্যাকশন ম্যাট্রিক্স' : 'Interaction Matrix', value: '19 Curated Pairs', to: '/drug-interactions' },
              { icon: BookOpen, label: isBn ? 'ক্লিনিক্যাল এভিডেন্স' : 'Clinical Evidence', value: '4 Indexed Guides', to: '/clinical-knowledge' },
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

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 sm:px-6 lg:px-8 py-10 space-y-12">
        {/* Section 1: Validated Risk Reduction */}
        <section id="benchmarks" className="scroll-mt-20 space-y-5">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <Badge variant="outline" className="mb-2 border-[#087F70]/40 text-[#087F70] dark:text-[#18D6CF]">
                {isBn ? 'লাইভ ইঞ্জিন ভ্যালিডেশন' : 'Core Challenge Deliverable'}
              </Badge>
              <h2 className="text-2xl font-bold flex items-center gap-2">
                <Activity className="h-5 w-5 text-[#087F70] dark:text-[#18D6CF]" />
                <span>
                  {isBn
                    ? 'যাচাইকৃত ঝুঁকি হ্রাস (সেফগার্ডের আগে বনাম পরে)'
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
                <Card className="h-full border-border/80 shadow-sm group-hover:border-[#087F70] group-hover:shadow-md transition-all">
                  <CardContent className="p-4 space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold font-mono text-muted-foreground group-hover:text-[#087F70] dark:group-hover:text-[#18D6CF]">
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
                    <div className="pt-1 flex items-center justify-end gap-1 text-[11px] font-semibold text-[#087F70] dark:text-[#18D6CF]">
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
                            className="hover:text-[#087F70] dark:hover:text-[#18D6CF] hover:underline"
                          >
                            {row.scenario}
                          </Link>
                        </td>
                        <td className="px-4 py-3.5 text-muted-foreground">
                          <div>{row.hazard}</div>
                          <div className="text-[11px] font-semibold text-[#087F70] dark:text-[#18D6CF] mt-0.5">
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
                                ? 'bg-emerald-600/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30 font-bold'
                                : 'bg-sky-600/15 text-sky-700 dark:text-sky-300 border-sky-500/30 font-bold'
                            }
                          >
                            {row.reduction}
                          </Badge>
                        </td>
                        <td className="px-4 py-3.5 text-right">
                          <Link
                            to={`/analyze?scenario=${row.scenarioParam}`}
                            className="inline-flex items-center gap-1 rounded-md border border-[#087F70]/35 bg-[#087F70]/10 px-2.5 py-1 text-[11px] font-semibold text-[#087F70] dark:text-[#18D6CF] hover:bg-[#087F70] hover:text-white transition-colors"
                          >
                            <span>Run</span>
                            <ArrowUpRight className="h-3 w-3" />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </section>

        {/* Section 2: Documented Clinical Safeguards */}
        <section id="safeguards" className="scroll-mt-20 space-y-5">
          <div>
            <Badge variant="outline" className="mb-2 border-[#087F70]/40 text-[#087F70] dark:text-[#18D6CF]">
              {isBn ? 'ডিটারমিনিস্টিক ক্লিনিক্যাল গার্ডরেইল' : 'Deterministic Safety Gates'}
            </Badge>
            <h2 className="text-2xl font-bold flex items-center gap-2">
              <ShieldAlert className="h-5 w-5 text-[#087F70] dark:text-[#18D6CF]" />
              <span>
                {isBn
                  ? 'নথিভুক্ত ৫-ডোমেইন ক্লিনিক্যাল ও এআই সেফগার্ড'
                  : 'Documented 5-Domain Clinical & AI Safeguards'}
              </span>
            </h2>
            <p className="text-xs sm:text-sm text-muted-foreground mt-1">
              {isBn
                ? 'সোর্স ফাইল লিংকে ক্লিক করে সরাসরি GitHub কোড বা অ্যাপের সংশ্লিষ্ট সেফটি স্ক্রিনে যেতে পারবেন।'
                : 'Click any source code path to inspect its GitHub implementation, or test each clinical domain live in the app.'}
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {SAFEGUARD_DOMAINS.map((item) => {
              const Icon = item.icon;
              return (
                <Card key={item.title} className="border-border/80 shadow-sm hover:border-[#087F70]/45 transition-colors flex flex-col justify-between">
                  <div>
                    <CardHeader className="pb-2">
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#087F70]/10 text-[#087F70] dark:text-[#18D6CF]">
                          <Icon className="h-4 w-4" />
                        </div>
                        <Badge variant="outline" className="text-[10px]">
                          {item.badge}
                        </Badge>
                      </div>
                      <CardTitle className="text-base font-bold text-foreground">
                        {isBn ? item.titleBn : item.title}
                      </CardTitle>
                      {isBn && (
                        <CardDescription className="text-[11px] font-mono">{item.title}</CardDescription>
                      )}
                    </CardHeader>
                    <CardContent className="text-xs text-muted-foreground leading-relaxed pb-3">
                      <p>{item.detail}</p>
                    </CardContent>
                  </div>
                  <div className="px-6 pb-4 pt-2 border-t border-border/60 flex items-center justify-between gap-2 text-[11px]">
                    <a
                      href={`${GITHUB_REPO}/blob/main/${item.source}`}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-mono text-[#087F70] dark:text-[#18D6CF] hover:underline truncate"
                    >
                      <span className="truncate">{item.source.split('/').pop()}</span>
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                    <Link
                      to={item.appRoute}
                      className="inline-flex items-center gap-1 font-semibold text-foreground hover:text-[#087F70] dark:hover:text-[#18D6CF] shrink-0"
                    >
                      <span>Test Live</span>
                      <ArrowRight className="h-3 w-3" />
                    </Link>
                  </div>
                </Card>
              );
            })}

            {/* Anti-Hallucination & Security Card */}
            <Card className="border-[#087F70]/40 bg-gradient-to-br from-[#087F70]/10 via-transparent to-[#18D6CF]/5 shadow-sm flex flex-col justify-between">
              <div>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#087F70]/20 text-[#087F70] dark:text-[#18D6CF]">
                      <Lock className="h-4 w-4" />
                    </div>
                    <Badge className="bg-[#087F70]/15 text-[#087F70] dark:text-[#18D6CF] border-[#087F70]/30 text-[10px]">
                      AI Safety & Audit
                    </Badge>
                  </div>
                  <CardTitle className="text-base font-bold">Anti-Hallucination, HITL & QR PDF</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2.5 text-xs text-muted-foreground leading-relaxed pb-3">
                  <p className="flex items-start gap-2">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0 mt-0.5" />
                    <span>
                      Two-stage DGDA grounding flags unmatched drug tokens as Unverified rather than hallucinating brands.
                    </span>
                  </p>
                  <p className="flex items-start gap-2">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0 mt-0.5" />
                    <span>
                      Decompression bomb bounds, prompt-injection sanitization & OCR_DEGRADED_FALLBACK resilience.
                    </span>
                  </p>
                  <p className="flex items-start gap-2">
                    <QrCode className="h-3.5 w-3.5 text-[#087F70] dark:text-[#18D6CF] shrink-0 mt-0.5" />
                    <span>
                      Every exported A4 PDF embeds an offline vector QR code linking directly to the verified report ID.
                    </span>
                  </p>
                </CardContent>
              </div>
              <div className="px-6 pb-4 pt-2 border-t border-border/60 flex items-center justify-between gap-2 text-[11px]">
                <a
                  href={`${GITHUB_REPO}/blob/main/backend/app/services/pdf_report_service.py`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 font-mono text-[#087F70] dark:text-[#18D6CF] hover:underline truncate"
                >
                  <span>pdf_report_service.py</span>
                  <ExternalLink className="h-3 w-3 shrink-0" />
                </a>
                <Link
                  to="/prescriptions"
                  className="inline-flex items-center gap-1 font-semibold text-foreground hover:text-[#087F70] dark:hover:text-[#18D6CF] shrink-0"
                >
                  <span>View Reports</span>
                  <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            </Card>
          </div>
        </section>

        {/* Section 3: Neuro-Symbolic Architecture */}
        <section id="architecture" className="scroll-mt-20 space-y-5">
          <div>
            <Badge variant="outline" className="mb-2 border-[#087F70]/40 text-[#087F70] dark:text-[#18D6CF]">
              {isBn ? 'নিউরো-সিম্বলিক সিস্টেম ডিজাইন' : 'Neuro-Symbolic Architecture'}
            </Badge>
            <h2 className="text-2xl font-bold flex items-center gap-2">
              <Brain className="h-5 w-5 text-[#087F70] dark:text-[#18D6CF]" />
              <span>Clinical Knowledge Graph & 8-Stage Pipeline</span>
            </h2>
            <p className="text-xs sm:text-sm text-muted-foreground mt-1">
              Hybrid architecture combining Vision LLM OCR, deterministic pharmacological rules, Multi-Output XGBoost, and SHAP feature attributions.
            </p>
          </div>

          {/* Clickable 3-Pillar Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {NEURO_SYMBOLIC_PILLARS.map((pillar) => {
              const Icon = pillar.icon;
              return (
                <Link key={pillar.title} to={pillar.to} className="group block">
                  <Card className="h-full border-border/80 shadow-sm group-hover:border-[#087F70] transition-all">
                    <CardContent className="p-4 space-y-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <Badge className="bg-[#087F70]/15 text-[#087F70] dark:text-[#18D6CF] border-[#087F70]/30 text-[11px]">
                          {pillar.tag}
                        </Badge>
                        <Icon className="h-4 w-4 text-[#087F70] dark:text-[#18D6CF]" />
                      </div>
                      <h3 className="text-sm font-bold text-foreground">{pillar.title}</h3>
                      <p className="text-xs text-muted-foreground leading-relaxed">{pillar.summary}</p>
                      <div className="pt-1 inline-flex items-center gap-1 text-[11px] font-semibold text-[#087F70] dark:text-[#18D6CF]">
                        <span>{pillar.cta}</span>
                        <ArrowRight className="h-3 w-3 group-hover:translate-x-0.5 transition-transform" />
                      </div>
                    </CardContent>
                  </Card>
                </Link>
              );
            })}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card className="lg:col-span-2 border-border/80 shadow-sm">
              <CardHeader className="pb-3">
                <CardTitle className="text-base flex items-center gap-2">
                  <Layers className="h-4 w-4 text-[#087F70] dark:text-[#18D6CF]" />
                  <span>8-Stage Clinical Audit Execution Flow</span>
                </CardTitle>
              </CardHeader>
              <CardContent className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {PIPELINE_STAGES.map((stage) => (
                  <Link
                    key={stage.step}
                    to={stage.to}
                    className="group flex items-start gap-3 rounded-xl border border-border bg-muted/35 p-3 hover:border-[#087F70]/60 hover:bg-muted/60 transition-all"
                  >
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#087F70]/15 font-mono text-xs font-bold text-[#087F70] dark:text-[#18D6CF]">
                      {stage.step}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-xs font-bold text-foreground group-hover:text-[#087F70] dark:group-hover:text-[#18D6CF]">
                          {stage.title}
                        </span>
                        <ArrowUpRight className="h-3 w-3 shrink-0 opacity-0 group-hover:opacity-100 text-[#087F70] transition-opacity" />
                      </div>
                      <div className="text-[11px] text-muted-foreground leading-snug mt-0.5">{stage.detail}</div>
                    </div>
                  </Link>
                ))}
              </CardContent>
            </Card>

            <Card className="border-border/80 shadow-sm flex flex-col justify-between">
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="text-base flex items-center gap-2">
                    <Cpu className="h-4 w-4 text-[#087F70] dark:text-[#18D6CF]" />
                    <span>Verification & Test Harness</span>
                  </CardTitle>
                  <button
                    type="button"
                    onClick={handleCopyCommands}
                    className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 text-[11px] font-medium text-muted-foreground hover:text-foreground hover:bg-muted"
                  >
                    {copiedCmd ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
                    <span>{copiedCmd ? 'Copied' : 'Copy'}</span>
                  </button>
                </div>
                <CardDescription className="text-xs">
                  Reproducible automated verification suites
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="rounded-xl bg-slate-950 text-emerald-300 p-3.5 font-mono space-y-1.5 overflow-x-auto border border-slate-800">
                  <div className="text-slate-400"># AI Engine Resilience (18 passed)</div>
                  <div>pytest ai_engine/tests/</div>
                  <div className="pt-1 text-slate-400"># Backend Clinical, i18n & QR PDF</div>
                  <div>pytest backend/tests/</div>
                  <div className="pt-1 text-slate-400"># Frontend UI & /docs Tests (49 passed)</div>
                  <div>npm test</div>
                </div>

                <div className="space-y-1.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Referenced Clinical Guidelines
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {CLINICAL_STANDARDS.map((std) => (
                      <Link key={std.name} to="/clinical-knowledge">
                        <Badge variant="outline" className="text-[10px] hover:border-[#087F70] cursor-pointer">
                          {std.name} · {std.scope}
                        </Badge>
                      </Link>
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 pt-1">
                  <Button asChild size="sm" variant="outline" className="text-xs flex-1">
                    <Link to="/clinical-knowledge">
                      <BookOpen className="h-3.5 w-3.5 mr-1.5" />
                      Clinical Knowledge
                    </Link>
                  </Button>
                  <Button asChild size="sm" variant="outline" className="text-xs flex-1">
                    <Link to="/dashboard">
                      <FlaskConical className="h-3.5 w-3.5 mr-1.5" />
                      Live Dashboard
                    </Link>
                  </Button>
                </div>
              </CardContent>
            </Card>
          </div>
        </section>

        {/* Section 4: REST API Contract + FastAPI Swagger Launchpad */}
        <section id="api-contract" className="scroll-mt-20 space-y-5">
          <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
            <div>
              <Badge variant="outline" className="mb-2 border-[#087F70]/40 text-[#087F70] dark:text-[#18D6CF]">
                {isBn ? 'ফাস্টএপিআই + লাইভ সোয়াগার' : 'FastAPI OpenAPI Integration'}
              </Badge>
              <h2 className="text-2xl font-bold flex items-center gap-2">
                <FileCode2 className="h-5 w-5 text-[#087F70] dark:text-[#18D6CF]" />
                <span>REST API Contract Explorer</span>
              </h2>
              <p className="text-xs sm:text-sm text-muted-foreground mt-1">
                Click any endpoint path to open it in FastAPI / Swagger UI, or jump directly to the live UI feature.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button asChild size="sm" className="bg-[#087F70] hover:bg-[#06685C] text-white text-xs gap-1.5">
                <a href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer">
                  <span>Open Live Swagger UI (/docs)</span>
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </Button>
              <Button asChild size="sm" variant="outline" className="text-xs gap-1.5">
                <a href={`${API_BASE_URL}/redoc`} target="_blank" rel="noreferrer">
                  <span>ReDoc (/redoc)</span>
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </Button>
            </div>
          </div>

          {/* Search & Method Filter Bar */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
            <div className="inline-flex rounded-lg border border-border bg-muted/40 p-1 w-fit">
              {(['ALL', 'GET', 'POST'] as const).map((method) => (
                <button
                  key={method}
                  type="button"
                  onClick={() => setMethodFilter(method)}
                  className={`px-3 py-1 rounded-md text-xs font-semibold transition-colors ${
                    methodFilter === method
                      ? 'bg-background text-foreground shadow-sm'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  {method}
                </button>
              ))}
            </div>

            <div className="relative w-full sm:w-96">
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              <input
                type="text"
                value={endpointQuery}
                onChange={(e) => setEndpointQuery(e.target.value)}
                placeholder="Filter endpoints (e.g. pdf, review, analyze)..."
                aria-label="Filter endpoints"
                className="w-full rounded-lg border border-border bg-background pl-9 pr-3 py-2 text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-[#087F70]"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            {filteredEndpoints.map((ep) => (
              <Card key={`${ep.method}-${ep.path}`} className="border-border/80 shadow-sm hover:border-[#087F70]/45 transition-colors flex flex-col justify-between">
                <CardContent className="p-4 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <a
                      href={ep.liveHref}
                      target="_blank"
                      rel="noreferrer"
                      className="group flex items-center gap-2 min-w-0 hover:text-[#087F70] dark:hover:text-[#18D6CF]"
                    >
                      <Badge
                        className={
                          ep.method === 'POST'
                            ? 'bg-sky-600/15 text-sky-700 dark:text-sky-300 border-sky-500/30 font-mono text-[11px]'
                            : 'bg-emerald-600/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30 font-mono text-[11px]'
                        }
                      >
                        {ep.method}
                      </Badge>
                      <code className="text-xs font-mono font-semibold text-foreground group-hover:text-[#087F70] dark:group-hover:text-[#18D6CF] group-hover:underline truncate">
                        {ep.path}
                      </code>
                      <ExternalLink className="h-3 w-3 shrink-0 opacity-50 group-hover:opacity-100" />
                    </a>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <Badge variant="outline" className="text-[10px]">
                        {ep.tag}
                      </Badge>
                      <Badge variant="outline" className="text-[10px] text-muted-foreground">
                        {ep.auth}
                      </Badge>
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    {isBn ? ep.summaryBn : ep.summary}
                  </p>
                  <div className="pt-1 flex items-center justify-between gap-2 border-t border-border/50 text-[11px]">
                    <a
                      href={ep.liveHref}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-[#087F70] dark:text-[#18D6CF] hover:underline"
                    >
                      <span>{ep.method === 'GET' && !ep.path.includes('{id}') ? 'Open Live Endpoint' : 'Open in Swagger'}</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                    <Link
                      to={ep.appRoute}
                      className="inline-flex items-center gap-1 font-semibold text-foreground hover:text-[#087F70] dark:hover:text-[#18D6CF]"
                    >
                      <span>{ep.appRouteLabel}</span>
                      <ArrowRight className="h-3 w-3" />
                    </Link>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>

        {/* Clinical Notice & Repo Reference Footer Banner */}
        <Card className="border-amber-500/30 bg-amber-500/5">
          <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs text-muted-foreground">
            <div className="flex items-start gap-3">
              <Sparkles className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <a
                  href={`${GITHUB_REPO}/blob/main/docs/CLINICAL_SAFEGUARDS.md`}
                  target="_blank"
                  rel="noreferrer"
                  className="font-semibold text-foreground hover:text-[#087F70] dark:hover:text-[#18D6CF] inline-flex items-center gap-1.5 hover:underline"
                >
                  <FileText className="h-3.5 w-3.5 text-[#087F70] dark:text-[#18D6CF]" />
                  <span>Repository Reference: docs/CLINICAL_SAFEGUARDS.md</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
                <p>{MEDICAL_SAFETY_DISCLAIMER}</p>
              </div>
            </div>
            <a
              href={GITHUB_REPO}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 shrink-0 rounded-lg border border-border bg-background px-3 py-2 font-semibold text-foreground hover:border-[#087F70] transition-colors"
            >
              <span>GitHub Repo</span>
              <ExternalLink className="h-3.5 w-3.5 text-[#087F70]" />
            </a>
          </CardContent>
        </Card>
      </main>
    </div>
  );
};
