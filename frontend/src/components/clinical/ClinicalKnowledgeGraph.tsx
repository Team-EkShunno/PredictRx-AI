import React, { Component, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Network, ShieldCheck, AlertTriangle, Sparkles, Info } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { PrescriptionAnalysisResult } from '@/types';
import { localizeClinicalMessage, localizeDdiText, localizeSeverity } from '@/utils/clinicalLocalization';

type NodeLayer = 0 | 1 | 2 | 3;
type NodeKind = 'med' | 'class' | 'context' | 'risk' | 'alternative' | 'safe';
type EdgeSeverity = 'CRITICAL' | 'WARNING' | 'SAFE' | 'NEUTRAL';

interface GraphNode {
  id: string;
  layer: NodeLayer;
  kind: NodeKind;
  label: string;
  sublabel?: string;
  severity?: EdgeSeverity;
  detail: string;
  x: number;
  y: number;
}

interface GraphEdge {
  id: string;
  from: string;
  to: string;
  severity: EdgeSeverity;
  reason: string;
}

function inferDrugClass(genericOrBrand: string): string {
  const g = (genericOrBrand || '').toLowerCase();
  if (/ketorolac|naproxen|diclofenac|ibuprofen|aceclofenac|etoricoxib|indomethacin|meloxicam/.test(g)) return 'NSAID';
  if (/losartan|olmesartan|valsartan|telmisartan|candesartan/.test(g)) return 'ARB';
  if (/ramipril|enalapril|lisinopril|captopril|perindopril/.test(g)) return 'ACEi';
  if (/furosemide|torsemide|bumetanide/.test(g)) return 'Loop Diuretic';
  if (/hydrochlorothiazide|indapamide/.test(g)) return 'Thiazide';
  if (/spironolactone|eplerenone/.test(g)) return 'K-Sparing Diuretic';
  if (/aspirin|clopidogrel|prasugrel|ticagrelor/.test(g)) return 'Antiplatelet';
  if (/warfarin|rivaroxaban|apixaban|dabigatran|heparin/.test(g)) return 'Anticoagulant';
  if (/omeprazole|esomeprazole|pantoprazole|rabeprazole|lansoprazole/.test(g)) return 'PPI';
  if (/metformin/.test(g)) return 'Biguanide';
  if (/linagliptin|sitagliptin|vildagliptin/.test(g)) return 'DPP-4 Inhibitor';
  if (/empagliflozin|dapagliflozin/.test(g)) return 'SGLT2 Inhibitor';
  if (/amoxicillin|ampicillin|penicillin/.test(g)) return 'Beta-Lactam';
  if (/azithromycin|clarithromycin|erythromycin/.test(g)) return 'Macrolide';
  if (/ciprofloxacin|levofloxacin|moxifloxacin/.test(g)) return 'Fluoroquinolone';
  if (/atorvastatin|rosuvastatin|simvastatin/.test(g)) return 'Statin';
  if (/paracetamol|acetaminophen/.test(g)) return 'Analgesic';
  if (/montelukast/.test(g)) return 'LTRA';
  if (/fexofenadine|cetirizine|rupatadine|bilastine/.test(g)) return 'Antihistamine';
  return 'Therapeutic Agent';
}

function buildKnowledgeGraph(result: PrescriptionAnalysisResult, isBn: boolean, lang: string) {
  const nodes: GraphNode[] = [];
  const edges: GraphEdge[] = [];
  const meds = (result.extracted_prescription || []).slice(0, 8);

  // Layer 0: Prescribed Medications
  const medNodeIds: Record<number, string> = {};
  const classToMedIds = new Map<string, string[]>();

  meds.forEach((m, idx) => {
    const id = `med-${idx}`;
    medNodeIds[idx] = id;
    const cls = inferDrugClass(m.generic_name || m.brand_name);
    classToMedIds.set(cls, [...(classToMedIds.get(cls) || []), id]);

    const hasCrit = (m.issues || []).some((i) => i.severity === 'CRITICAL');
    const hasWarn = (m.issues || []).some((i) => i.severity === 'WARNING');
    const sev: EdgeSeverity = hasCrit ? 'CRITICAL' : hasWarn ? 'WARNING' : 'SAFE';

    nodes.push({
      id,
      layer: 0,
      kind: 'med',
      label: m.brand_name,
      sublabel: m.generic_name || (isBn ? 'অযাচাইকৃত' : 'Unverified'),
      severity: sev,
      detail: isBn
        ? `${m.brand_name} (${m.generic_name || 'অযাচাইকৃত'}) — শ্রেণি: ${cls}${m.strength ? `, মাত্রা: ${m.strength}` : ''}`
        : `${m.brand_name} (${m.generic_name || 'Unverified'}) — Class: ${cls}${m.strength ? `, Strength: ${m.strength}` : ''}`,
      x: 0,
      y: 0,
    });
  });

  // Layer 1: Drug Classes
  const classNodeIds = new Map<string, string>();
  Array.from(classToMedIds.entries()).forEach(([cls, linkedMedIds], idx) => {
    const cid = `cls-${idx}`;
    classNodeIds.set(cls, cid);
    nodes.push({
      id: cid,
      layer: 1,
      kind: 'class',
      label: cls,
      sublabel: isBn ? `${linkedMedIds.length}টি ওষুধ` : `${linkedMedIds.length} drug(s)`,
      severity: 'NEUTRAL',
      detail: isBn
        ? `ফার্মাকোলজিক্যাল শ্রেণি: ${cls} (${linkedMedIds.length}টি নির্ধারিত ওষুধ যুক্ত)`
        : `Pharmacological class: ${cls} (${linkedMedIds.length} prescribed medication(s) mapped)`,
      x: 0,
      y: 0,
    });
    linkedMedIds.forEach((mid) => {
      edges.push({
        id: `e-${mid}-${cid}`,
        from: mid,
        to: cid,
        severity: 'NEUTRAL',
        reason: isBn ? `${cls} শ্রেণির অন্তর্ভুক্ত` : `Belongs to ${cls} class`,
      });
    });
  });

  // Layer 2: Patient Context (Comorbidities, Labs, Allergies)
  const ctxNodes: Array<{ id: string; label: string; sublabel?: string; sev: EdgeSeverity; detail: string; matchKey: string }> = [];
  const ctx = result.patient_context;
  if (typeof ctx?.egfr === 'number' && ctx.egfr < 60) {
    const stage = ctx.egfr < 15 ? 5 : ctx.egfr < 30 ? 4 : 3;
    ctxNodes.push({
      id: 'ctx-egfr',
      label: `eGFR ${ctx.egfr}`,
      sublabel: isBn ? `CKD স্টেজ ${stage}` : `CKD Stage ${stage}`,
      sev: ctx.egfr < 30 ? 'CRITICAL' : 'WARNING',
      detail: isBn
        ? `হ্রাসপ্রাপ্ত কিডনি কার্যক্ষমতা (eGFR ${ctx.egfr} mL/min, CKD স্টেজ ${stage})`
        : `Impaired renal filtration (eGFR ${ctx.egfr} mL/min, CKD Stage ${stage})`,
      matchKey: 'renal',
    });
  }
  (ctx?.allergies || []).slice(0, 2).forEach((allergy, idx) => {
    ctxNodes.push({
      id: `ctx-allergy-${idx}`,
      label: isBn ? `অ্যালার্জি: ${allergy}` : `Allergy: ${allergy}`,
      sublabel: isBn ? 'নথিভুক্ত ঝুঁকি' : 'Documented',
      sev: 'CRITICAL',
      detail: isBn
        ? `রোগীর নথিভুক্ত ${allergy} অ্যালার্জি`
        : `Documented patient allergy to ${allergy}`,
      matchKey: allergy.toLowerCase(),
    });
  });
  (ctx?.conditions || []).slice(0, 2).forEach((cond, idx) => {
    ctxNodes.push({
      id: `ctx-cond-${idx}`,
      label: cond,
      sublabel: isBn ? 'রোগের ইতিহাস' : 'Comorbidity',
      sev: /ckd|kidney|renal|heart/i.test(cond) ? 'WARNING' : 'NEUTRAL',
      detail: isBn ? `সহ-অবস্থানরত রোগ: ${cond}` : `Active comorbidity: ${cond}`,
      matchKey: cond.toLowerCase(),
    });
  });
  if (ctxNodes.length === 0) {
    ctxNodes.push({
      id: 'ctx-baseline',
      label: isBn ? 'রোগীর বেসলাইন' : 'Patient Baseline',
      sublabel: ctx?.age ? (isBn ? `বয়স ${ctx.age}` : `Age ${ctx.age}`) : undefined,
      sev: 'SAFE',
      detail: isBn
        ? 'কোনো গুরুতর বেসলাইন কিডনি রোগ বা অ্যালার্জি নথিভুক্ত নেই।'
        : 'No critical baseline renal impairment or drug allergies documented.',
      matchKey: 'baseline',
    });
  }

  ctxNodes.forEach((cn) => {
    nodes.push({
      id: cn.id,
      layer: 2,
      kind: 'context',
      label: cn.label,
      sublabel: cn.sublabel,
      severity: cn.sev,
      detail: cn.detail,
      x: 0,
      y: 0,
    });
  });

  // Layer 3: Risks (DDIs + Guardrails) & Safe Alternatives
  const riskNodesAdded: string[] = [];
  const interactions = (result.drug_interactions || []).slice(0, 5);
  interactions.forEach((inter, idx) => {
    const rid = `risk-ddi-${idx}`;
    riskNodesAdded.push(rid);
    const sev: EdgeSeverity = inter.severity === 'CRITICAL' ? 'CRITICAL' : 'WARNING';
    const sigText = localizeDdiText(inter.clinical_significance, lang);
    nodes.push({
      id: rid,
      layer: 3,
      kind: 'risk',
      label: `${inter.drug_a} ↔ ${inter.drug_b}`,
      sublabel: localizeSeverity(inter.severity, lang),
      severity: sev,
      detail: sigText,
      x: 0,
      y: 0,
    });

    // Link relevant Layer 1 classes (or first class) to this risk
    let linkedFromClass = false;
    classNodeIds.forEach((cid, clsName) => {
      const pairStr = `${inter.drug_a} ${inter.drug_b} ${inter.mechanism || ''}`.toLowerCase();
      if (pairStr.includes(clsName.toLowerCase()) || meds.some((m) => inferDrugClass(m.generic_name || m.brand_name) === clsName && pairStr.includes((m.generic_name || '').toLowerCase()))) {
        edges.push({
          id: `e-${cid}-${rid}`,
          from: cid,
          to: rid,
          severity: sev,
          reason: sigText,
        });
        linkedFromClass = true;
      }
    });
    if (!linkedFromClass && classNodeIds.size > 0) {
      const firstCid = Array.from(classNodeIds.values())[0];
      edges.push({ id: `e-${firstCid}-${rid}`, from: firstCid, to: rid, severity: sev, reason: sigText });
    }
  });

  // Link patient context to critical guardrails or classes
  meds.forEach((m, idx) => {
    const cls = inferDrugClass(m.generic_name || m.brand_name);
    const cid = classNodeIds.get(cls);
    const critIssue = (m.issues || []).find((i) => i.severity === 'CRITICAL');
    if (critIssue) {
      const rid = `risk-guard-${idx}`;
      if (riskNodesAdded.length < 7) {
        riskNodesAdded.push(rid);
        const msg = localizeClinicalMessage(critIssue.message, lang);
        nodes.push({
          id: rid,
          layer: 3,
          kind: 'risk',
          label: isBn ? `${m.brand_name} ঝুঁকি` : `${m.brand_name} Alert`,
          sublabel: localizeSeverity(critIssue.severity, lang),
          severity: 'CRITICAL',
          detail: msg,
          x: 0,
          y: 0,
        });
        const srcId = ctxNodes[0]?.id || cid || medNodeIds[idx];
        edges.push({ id: `e-${srcId}-${rid}`, from: srcId, to: rid, severity: 'CRITICAL', reason: msg });
        if (cid && cid !== srcId) {
          edges.push({ id: `e-${cid}-${srcId}`, from: cid, to: srcId, severity: 'WARNING', reason: msg });
        }
      }
    }
  });

  // Link classes to context nodes if no direct risk edge connected context yet
  ctxNodes.forEach((cn) => {
    const hasEdge = edges.some((e) => e.from === cn.id || e.to === cn.id);
    if (!hasEdge && classNodeIds.size > 0) {
      const firstCid = Array.from(classNodeIds.values())[0];
      edges.push({
        id: `e-${firstCid}-${cn.id}`,
        from: firstCid,
        to: cn.id,
        severity: cn.sev === 'CRITICAL' ? 'WARNING' : 'NEUTRAL',
        reason: cn.detail,
      });
    }
  });

  // Safer Alternatives in Layer 3
  (result.safer_alternatives || []).slice(0, 3).forEach((alt, idx) => {
    const aid = `alt-${idx}`;
    nodes.push({
      id: aid,
      layer: 3,
      kind: 'alternative',
      label: `→ ${alt.alternative_brand}`,
      sublabel: alt.alternative_generic,
      severity: 'SAFE',
      detail: isBn
        ? `${alt.original_brand}-এর নিরাপদ বিকল্প: ${alt.alternative_brand} (${alt.alternative_generic})`
        : `Safer alternative for ${alt.original_brand}: ${alt.alternative_brand} (${alt.alternative_generic})`,
      x: 0,
      y: 0,
    });
    const targetCls = inferDrugClass(alt.original_generic || alt.original_brand);
    const cid = classNodeIds.get(targetCls) || Array.from(classNodeIds.values())[0];
    if (cid) {
      edges.push({
        id: `e-${cid}-${aid}`,
        from: cid,
        to: aid,
        severity: 'SAFE',
        reason: isBn ? `নিরাপদ বিকল্প: ${alt.alternative_generic}` : `Safe switch to ${alt.alternative_generic}`,
      });
    }
  });

  // Graceful 0-DDI Safe Pathway
  if (riskNodesAdded.length === 0) {
    const safeId = 'safe-pathway';
    nodes.push({
      id: safeId,
      layer: 3,
      kind: 'safe',
      label: isBn ? 'নিরাপদ থেরাপি পথ' : 'Verified Safe Pathway',
      sublabel: isBn ? '০টি ঝুঁকিপূর্ণ সংঘাত' : '0 Risk Edges Detected',
      severity: 'SAFE',
      detail: isBn
        ? 'নির্ধারিত ওষুধসমূহ এবং রোগীর তথ্যের মধ্যে কোনো ক্ষতিকর মিথস্ক্রিয়া বা নিষেধাজ্ঞা পাওয়া যায়নি।'
        : 'No adverse drug interactions or clinical contraindications detected across prescribed medications.',
      x: 0,
      y: 0,
    });
    ctxNodes.forEach((cn) => {
      edges.push({
        id: `e-${cn.id}-${safeId}`,
        from: cn.id,
        to: safeId,
        severity: 'SAFE',
        reason: isBn ? 'নিরাপদ ক্লিনিক্যাল পথ' : 'Verified safe clinical pathway',
      });
    });
  }

  // Compute deterministic (x, y) coordinates per layer
  const layerX: Record<NodeLayer, number> = { 0: 110, 1: 345, 2: 580, 3: 810 };
  const rowHeight = 68;
  let maxLayerCount = 1;
  ([0, 1, 2, 3] as NodeLayer[]).forEach((layer) => {
    const count = nodes.filter((n) => n.layer === layer).length;
    if (count > maxLayerCount) maxLayerCount = count;
  });
  const svgHeight = Math.max(250, maxLayerCount * rowHeight + 60);

  ([0, 1, 2, 3] as NodeLayer[]).forEach((layer) => {
    const layerNodes = nodes.filter((n) => n.layer === layer);
    const totalH = layerNodes.length * rowHeight;
    const startY = (svgHeight - totalH) / 2 + rowHeight / 2 + 12;
    layerNodes.forEach((n, i) => {
      n.x = layerX[layer];
      n.y = startY + i * rowHeight;
    });
  });

  return { nodes, edges, svgHeight, riskCount: riskNodesAdded.length };
}

class GraphErrorBoundary extends Component<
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

export const ClinicalKnowledgeGraph: React.FC<{ result: PrescriptionAnalysisResult }> = ({ result }) => {
  const { i18n } = useTranslation();
  const lang = i18n.language || 'bn';
  const isBn = lang.toLowerCase().startsWith('bn');
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);

  const { nodes, edges, svgHeight, riskCount } = useMemo(
    () => buildKnowledgeGraph(result, isBn, lang),
    [result, isBn, lang]
  );

  const activeNodeId = hoveredNodeId || selectedNodeId;
  const connectedNodeIds = useMemo(() => {
    if (!activeNodeId) return new Set<string>();
    const set = new Set<string>([activeNodeId]);
    edges.forEach((e) => {
      if (e.from === activeNodeId) set.add(e.to);
      if (e.to === activeNodeId) set.add(e.from);
    });
    return set;
  }, [activeNodeId, edges]);

  const activeNode = nodes.find((n) => n.id === activeNodeId) || null;
  const activeEdges = activeNode
    ? edges.filter((e) => e.from === activeNode.id || e.to === activeNode.id)
    : [];

  const nodeMap = new Map(nodes.map((n) => [n.id, n]));

  const layerHeaders = isBn
    ? ['নির্ধারিত ওষুধ', 'থেরাপিউটিক শ্রেণি', 'রোগীর ঝুঁকি কনটেক্সট', 'ঝুঁকি ও নিরাপদ বিকল্প']
    : ['Prescribed Meds', 'Drug Class', 'Patient Context', 'Risks & Alternatives'];

  const edgeStroke = (sev: EdgeSeverity) =>
    sev === 'CRITICAL'
      ? '#ef4444'
      : sev === 'WARNING'
      ? '#f59e0b'
      : sev === 'SAFE'
      ? '#10b981'
      : '#64748b';

  const nodeColors = (n: GraphNode) => {
    if (n.kind === 'alternative' || n.kind === 'safe') {
      return 'fill-emerald-500/15 stroke-emerald-500';
    }
    if (n.severity === 'CRITICAL') return 'fill-red-500/15 stroke-red-500';
    if (n.severity === 'WARNING') return 'fill-amber-500/15 stroke-amber-500';
    if (n.kind === 'class') return 'fill-sky-500/10 stroke-sky-500/70';
    return 'fill-teal-500/10 stroke-teal-500/70';
  };

  return (
    <GraphErrorBoundary
      fallbackText={isBn ? 'নলেজ গ্রাফ লোড করা যায়নি।' : 'Knowledge graph unavailable for this payload.'}
    >
      <Card className="border-border shadow-sm">
        <CardHeader className="pb-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <Network className="h-4 w-4 text-primary" />
                <CardTitle className="text-base font-bold">
                  {isBn
                    ? 'ক্লিনিক্যাল ড্রাগ নলেজ গ্রাফ'
                    : 'Clinical Drug Knowledge Graph'}
                </CardTitle>
                <Badge variant="outline" className="text-[10px] font-mono">
                  {isBn ? 'গ্রাফ এক্সপ্লেইনেবিলিটি' : 'Knowledge Graph'}
                </Badge>
              </div>
              <CardDescription className="text-xs mt-1">
                {isBn
                  ? 'ওষুধ, ফার্মাকোলজিক্যাল শ্রেণি, রোগীর অবস্থা এবং ক্লিনিক্যাল ঝুঁকি/বিকল্পের আন্তঃসম্পর্ক দেখতে যেকোনো নোডে ক্লিক বা হোভার করুন।'
                  : 'Click or hover any node to trace relationships between prescribed drugs, classes, patient context, and clinical risks.'}
              </CardDescription>
            </div>

            <Badge
              variant={riskCount > 0 ? 'critical' : 'success'}
              className="text-xs self-start sm:self-center"
            >
              {riskCount > 0 ? (
                <span className="flex items-center gap-1">
                  <AlertTriangle className="h-3 w-3" />
                  {isBn ? `${riskCount}টি ঝুঁকি পাথওয়ে` : `${riskCount} Risk Pathway(s)`}
                </span>
              ) : (
                <span className="flex items-center gap-1">
                  <ShieldCheck className="h-3 w-3" />
                  {isBn ? '০টি ঝুঁকি (নিরাপদ)' : '0 Risk Edges (Safe)'}
                </span>
              )}
            </Badge>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {/* Legend */}
          <div className="flex flex-wrap items-center gap-4 text-[11px] text-muted-foreground">
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-red-500" />
              {isBn ? 'গুরুতর ঝুঁকি' : 'Critical Risk'}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-amber-500" />
              {isBn ? 'সতর্কতা / মাঝারি' : 'Warning / Moderate'}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
              {isBn ? 'নিরাপদ / বিকল্প' : 'Safe / Alternative'}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-sky-500" />
              {isBn ? 'ওষুধের শ্রেণি' : 'Drug Class'}
            </span>
          </div>

          {/* Responsive SVG Graph */}
          <div className="w-full overflow-x-auto rounded-xl border border-border bg-muted/20 p-2">
            <svg
              viewBox={`0 0 920 ${svgHeight}`}
              className="w-full min-w-[700px] h-auto select-none"
              role="img"
              aria-label={isBn ? 'ক্লিনিক্যাল ড্রাগ নলেজ গ্রাফ' : 'Clinical Drug Knowledge Graph'}
            >
              {/* Column Headers */}
              {[110, 345, 580, 810].map((cx, i) => (
                <text
                  key={layerHeaders[i]}
                  x={cx}
                  y={18}
                  textAnchor="middle"
                  className="fill-muted-foreground text-[10px] font-semibold uppercase tracking-wider"
                >
                  {layerHeaders[i]}
                </text>
              ))}

              {/* Edges */}
              {edges.map((e) => {
                const fromNode = nodeMap.get(e.from);
                const toNode = nodeMap.get(e.to);
                if (!fromNode || !toNode) return null;
                const x1 = fromNode.x + 86;
                const y1 = fromNode.y;
                const x2 = toNode.x - 86;
                const y2 = toNode.y;
                const mx = (x1 + x2) / 2;
                const isHighlighted =
                  !activeNodeId || (connectedNodeIds.has(e.from) && connectedNodeIds.has(e.to) && (e.from === activeNodeId || e.to === activeNodeId));

                return (
                  <path
                    key={e.id}
                    d={`M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`}
                    fill="none"
                    stroke={edgeStroke(e.severity)}
                    strokeWidth={isHighlighted && activeNodeId ? 2.5 : 1.5}
                    strokeOpacity={isHighlighted ? 0.85 : 0.18}
                    strokeDasharray={e.severity === 'SAFE' ? '4 2' : undefined}
                  />
                );
              })}

              {/* Nodes */}
              {nodes.map((n) => {
                const isDimmed = Boolean(activeNodeId && !connectedNodeIds.has(n.id));
                const isSelected = activeNodeId === n.id;
                const truncLabel = n.label.length > 24 ? `${n.label.slice(0, 22)}…` : n.label;
                const truncSub = n.sublabel && n.sublabel.length > 25 ? `${n.sublabel.slice(0, 23)}…` : n.sublabel;

                return (
                  <g
                    key={n.id}
                    transform={`translate(${n.x - 86}, ${n.y - 24})`}
                    onClick={() => setSelectedNodeId(selectedNodeId === n.id ? null : n.id)}
                    onMouseEnter={() => setHoveredNodeId(n.id)}
                    onMouseLeave={() => setHoveredNodeId(null)}
                    className="cursor-pointer transition-opacity duration-150"
                    style={{ opacity: isDimmed ? 0.28 : 1 }}
                  >
                    <rect
                      width={172}
                      height={48}
                      rx={8}
                      strokeWidth={isSelected ? 2.2 : 1.4}
                      className={nodeColors(n)}
                    />
                    <text
                      x={86}
                      y={20}
                      textAnchor="middle"
                      className="fill-foreground text-[11px] font-semibold"
                    >
                      {truncLabel}
                    </text>
                    {truncSub && (
                      <text
                        x={86}
                        y={35}
                        textAnchor="middle"
                        className="fill-muted-foreground text-[9.5px]"
                      >
                        {truncSub}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>
          </div>

          {/* Interactive Node Detail Card */}
          <div className="p-3 rounded-lg border border-border bg-card text-xs">
            {activeNode ? (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-foreground flex items-center gap-1.5">
                    <Sparkles className="h-3.5 w-3.5 text-primary" />
                    {activeNode.label}
                  </span>
                  <Badge variant="outline" className="text-[10px]">
                    {activeNode.kind.toUpperCase()}
                  </Badge>
                </div>
                <p className="text-muted-foreground">{activeNode.detail}</p>
                {activeEdges.length > 0 && (
                  <div className="pt-1.5 border-t border-border/60 space-y-1">
                    {activeEdges.slice(0, 4).map((edge) => (
                      <p key={edge.id} className="text-[11px] text-foreground/85">
                        • {edge.reason}
                      </p>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="flex items-center gap-2 text-muted-foreground">
                <Info className="h-4 w-4 shrink-0 text-primary" />
                <span>
                  {isBn
                    ? 'সংযোগের কারণ দেখতে উপরের যেকোনো নোডে ক্লিক বা হোভার করুন।'
                    : 'Hover or click any node above to inspect its clinical connection rationale.'}
                </span>
              </div>
            )}
          </div>
        </CardContent>
      </Card>
    </GraphErrorBoundary>
  );
};
