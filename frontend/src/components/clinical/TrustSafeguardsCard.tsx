import React from 'react';
import { useTranslation } from 'react-i18next';
import { ShieldCheck, Lock, UserCheck, Scale, Sparkles } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';

export const TrustSafeguardsCard: React.FC<{ className?: string }> = ({ className }) => {
  const { i18n } = useTranslation();
  const isBn = Boolean(i18n.language && i18n.language.toLowerCase().startsWith('bn'));

  const pillars = [
    {
      icon: UserCheck,
      title: isBn ? 'চিকিৎসক-নিয়ন্ত্রিত পর্যালোচনা (HITL)' : 'Human-in-the-Loop Governance',
      body: isBn
        ? 'এআই কখনোই স্বয়ংক্রিয়ভাবে ওষুধ পরিবর্তন বা প্রেসক্রাইব করে না। প্রতিটি অডিট চূড়ান্ত অনুমোদনের জন্য নিবন্ধিত চিকিৎসকের (BMDC) সাইন-অফের ওপর নির্ভরশীল।'
        : 'AI never prescribes autonomously. Every safety finding requires licensed clinician verification and BMDC sign-off before clinical action.',
      badge: isBn ? 'বাধ্যতামূলক সাইন-অফ' : 'Clinician Sign-Off',
    },
    {
      icon: Lock,
      title: isBn ? 'গোপনীয়তা ও ডেটা সুরক্ষা (Data Sovereignty)' : 'Privacy & Data Sovereignty',
      body: isBn
        ? 'ক্লায়েন্ট-সাইড পরিচয় গোপন মোড (PII Masking) সমর্থিত, ব্যক্তিগত প্রেসক্রিপশন দিয়ে কোনো মডেল ট্রেইন করা হয় না এবং প্রতিটি অ্যাক্সেস অডিট লগে সংরক্ষিত থাকে।'
        : 'Supports client-side PII anonymization for reports/FHIR exports, zero model training on private prescriptions, and immutable audit logging.',
      badge: isBn ? 'PII মাস্কিং' : 'PII Anonymization',
    },
    {
      icon: ShieldCheck,
      title: isBn ? 'যাচাইকৃত ক্লিনিক্যাল গার্ডরেল' : 'Validated Clinical Guardrails',
      body: isBn
        ? 'Vision ও ML-এর ওপরে ১০০% ডিটারমিনিস্টিক DDI, কিডনি (eGFR/CKD), অ্যালার্জি এবং ডোজ সিলিং রুলস ("AI Reads, Rules Decide") কাজ করে।'
        : '100% deterministic DDI, renal/CKD, allergy, and dosage-ceiling rules layered over Vision/ML outputs ("AI Reads, Rules Decide").',
      badge: 'DGDA • KDIGO • BNF',
    },
    {
      icon: Scale,
      title: isBn ? 'ব্যাখ্যাযোগ্য এআই ও সীমাবদ্ধতা' : 'Explainability & Bias Disclaimer',
      body: isBn
        ? 'প্রতিটি রিস্ক স্কোরের সাথে SHAP ফিচার অ্যাট্রিবিউশন ও নলেজ গ্রাফ দেখানো হয়। এটি শুধুমাত্র ক্লিনিক্যাল ডিসিশন সাপোর্ট—চূড়ান্ত চিকিৎসা সিদ্ধান্ত চিকিৎসকের।'
        : 'Every risk score includes SHAP feature attribution and Knowledge Graph provenance. Advisory decision support only—not a substitute for clinical judgment.',
      badge: isBn ? 'SHAP XAI' : 'SHAP XAI',
    },
  ];

  return (
    <Card className={`border-border shadow-sm ${className || ''}`}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center space-x-2">
            <Sparkles className="h-4 w-4 text-primary" />
            <CardTitle className="text-sm font-bold">
              {isBn
                ? 'বিশ্বাস, গোপনীয়তা ও ক্লিনিক্যাল সুরক্ষা নীতিমালা'
                : 'Trust, Privacy & Clinical Safeguards'}
            </CardTitle>
          </div>
          <Badge variant="outline" className="text-[10px] font-mono border-emerald-500/40 text-emerald-700 dark:text-emerald-300">
            {isBn ? 'দায়িত্বশীল এআই কমপ্লায়েন্ট' : 'Responsible AI Compliant'}
          </Badge>
        </div>
        <CardDescription className="text-xs">
          {isBn
            ? 'রোগীর তথ্যের গোপনীয়তা, মানব-নিয়ন্ত্রিত সিদ্ধান্ত এবং ক্লিনিক্যাল নিরাপত্তার জন্য PredictRx-AI-এর মূল স্তম্ভসমূহ।'
            : 'Core governance pillars ensuring patient data sovereignty, deterministic safety verification, and clinician oversight.'}
        </CardDescription>
      </CardHeader>

      <CardContent>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {pillars.map((p) => {
            const Icon = p.icon;
            return (
              <div
                key={p.title}
                className="p-3.5 rounded-xl border border-border bg-muted/25 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
                    <Icon className="h-3.5 w-3.5 text-primary shrink-0" />
                    {p.title}
                  </span>
                  <Badge variant="secondary" className="text-[10px] shrink-0">
                    {p.badge}
                  </Badge>
                </div>
                <p className="text-[11px] text-muted-foreground leading-relaxed">{p.body}</p>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
};
