"""Lightweight Hybrid Clinical RAG Engine (BM25 + Character N-gram Dense Similarity).

Retrieves patient- and interaction-specific clinical guideline chunks from BNF,
KDIGO 2024, ADA 2025, DGDA Bangladesh, CMAJ, and AGS Beers Criteria without
requiring external vector database infrastructure.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List

from app.schemas.analysis import (
    DrugInteractionSchema,
    EvidenceCitationSchema,
    PatientContextSchema,
    ValidatedMedicineSchema,
)


@dataclass(frozen=True)
class GuidelineChunk:
    chunk_id: str
    source: str
    title: str
    year: int
    url: str
    quote: str
    keywords: tuple[str, ...]


CLINICAL_CORPUS: tuple[GuidelineChunk, ...] = (
    GuidelineChunk(
        chunk_id="kdigo_2024_nsaid_ckd",
        source="KDIGO 2024 Practice Guideline",
        title="Chronic Kidney Disease Evaluation & Management: NSAID Avoidance",
        year=2024,
        url="https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        quote="Avoid systemic NSAIDs (ketorolac, diclofenac, ibuprofen, naproxen) in patients with eGFR <60 mL/min/1.73 m2 due to afferent arteriolar vasoconstriction and acute kidney injury risk.",
        keywords=("ckd", "renal", "egfr", "creatinine", "nsaid", "ketorolac", "diclofenac", "naproxen", "ibuprofen", "aki"),
    ),
    GuidelineChunk(
        chunk_id="dgda_ketorolac_5day",
        source="DGDA / FDA Pharmacovigilance Advisory",
        title="Ketorolac Tromethamine — Strict 5-Day Maximum Duration Ceiling",
        year=2023,
        url="https://www.accessdata.fda.gov/drugsatfda_docs/label/2013/019645s019lbl.pdf",
        quote="Combined oral and parenteral ketorolac therapy must not exceed 5 days; prolonged use sharply elevates fatal GI hemorrhage and renal papillary necrosis risk.",
        keywords=("ketorolac", "rolac", "torax", "ketonic", "duration", "5 days", "gi bleed", "hemorrhage", "ulcer"),
    ),
    GuidelineChunk(
        chunk_id="cmaj_2013_triple_whammy",
        source="CMAJ 2013 Cohort Study (Lapi et al.)",
        title="Triple Whammy: Concurrent ACEi/ARB + Diuretic + NSAID and AKI Risk",
        year=2013,
        url="https://www.cmaj.ca/content/185/4/E179",
        quote="Triple therapy combining diuretics, ACE inhibitors or ARBs, and NSAIDs increases acute kidney injury rate by 31% (RR 1.31), peaking within the first 30 days.",
        keywords=("triple whammy", "losartan", "olmesartan", "ramipril", "enalapril", "furosemide", "lasix", "diuretic", "nsaid", "arb", "acei"),
    ),
    GuidelineChunk(
        chunk_id="bnf_2024_anticoag_nsaid",
        source="BNF 2024 (Anticoagulants & Antiplatelets)",
        title="NSAIDs + Anticoagulants / Antiplatelets GI Hemorrhage Hazard",
        year=2024,
        url="https://bnf.nice.org.uk/interactions/",
        quote="Avoid concomitant systemic NSAIDs with warfarin, DOACs (rivaroxaban, apixaban), or antiplatelets (aspirin, clopidogrel) due to synergistic upper GI bleeding risk.",
        keywords=("warfarin", "rivaroxaban", "apixaban", "clopidogrel", "aspirin", "anticoagulant", "bleed", "nsaid", "steroid", "prednisolone"),
    ),
    GuidelineChunk(
        chunk_id="mhra_pediatric_aspirin_reye",
        source="BNF for Children / MHRA Advisory",
        title="Aspirin Contraindication Under 16 Years (Reye's Syndrome)",
        year=2024,
        url="https://bnf.nice.org.uk/drugs/aspirin/",
        quote="Aspirin is contraindicated in children and adolescents under 16 years (except Kawasaki disease) due to the risk of fatal Reye's syndrome.",
        keywords=("aspirin", "ecospirin", "pediatric", "child", "reye", "fever", "paracetamol"),
    ),
    GuidelineChunk(
        chunk_id="ada_2025_metformin_egfr",
        source="ADA Standards of Care 2025",
        title="Metformin & SGLT2i Renal Thresholds in Type 2 Diabetes",
        year=2025,
        url="https://diabetesjournals.org/care/issue/48/Supplement_1",
        quote="Metformin is contraindicated when eGFR <30 mL/min/1.73 m2 due to lactic acidosis risk; reassess benefit-risk and cap dose when eGFR is 30-45 mL/min/1.73 m2.",
        keywords=("diabetes", "metformin", "hba1c", "egfr", "ckd", "linagliptin", "empagliflozin", "dapagliflozin", "lactic acidosis"),
    ),
    GuidelineChunk(
        chunk_id="beers_2023_geriatric_cns",
        source="AGS Beers Criteria 2023",
        title="Potentially Inappropriate Medications in Older Adults (Falls, Anticholinergic, NSAID)",
        year=2023,
        url="https://agsjournals.onlinelibrary.wiley.com/doi/10.1111/jgs.18372",
        quote="Avoid chronic systemic NSAIDs, benzodiazepines (clonazepam, diazepam), and high-anticholinergic agents in adults >=65 years due to GI bleed, delirium, and fall risk.",
        keywords=("elderly", "geriatric", "beers", "clonazepam", "diazepam", "alprazolam", "quetiapine", "dementia", "falls", "nsaid"),
    ),
    GuidelineChunk(
        chunk_id="bnf_2024_qt_prolongation",
        source="BNF 2024 / CredibleMeds QT Advisory",
        title="Additive QT Prolongation with Macrolides, Fluoroquinolones & Antiemetics",
        year=2024,
        url="https://bnf.nice.org.uk/treatment-summaries/arrhythmias/",
        quote="Combining multiple QT-prolonging drugs (azithromycin, ciprofloxacin, levofloxacin, domperidone, ondansetron, quetiapine, amiodarone) elevates Torsades de Pointes risk.",
        keywords=("qt", "azithromycin", "ciprofloxacin", "levofloxacin", "domperidone", "ondansetron", "quetiapine", "amiodarone", "arrhythmia", "cardiovascular"),
    ),
    GuidelineChunk(
        chunk_id="dgda_bd_paracetamol_ceiling",
        source="DGDA Bangladesh National Formulary",
        title="Paracetamol Adult & Hepatic/Geriatric Daily Dose Ceiling",
        year=2024,
        url="https://dgda.gov.bd/",
        quote="Maximum adult paracetamol dose is 4 g/day, reduced to 3 g/day in elderly, malnourished, or hepatic impairment patients; verify combination products to avoid duplication.",
        keywords=("paracetamol", "napa", "ace", "hepatic", "liver", "duplicate", "acetaminophen"),
    ),
    GuidelineChunk(
        chunk_id="bnf_2024_pregnancy_teratogens",
        source="BNF 2024 / RCOG Pregnancy Prescribing Guideline",
        title="Teratogenic & Pregnancy-Contraindicated Medications (Fluoroquinolones, Warfarin, NSAIDs, ACEi/ARB)",
        year=2024,
        url="https://bnf.nice.org.uk/guidance/prescribing-in-pregnancy/",
        quote="Avoid fluoroquinolones (ciprofloxacin, levofloxacin), warfarin, methotrexate, isotretinoin, and ACEi/ARBs during pregnancy due to fetal arthropathy, teratogenicity, and fetotoxicity; prefer pregnancy-safe alternatives such as beta-lactams or paracetamol.",
        keywords=("pregnancy", "pregnant", "gestation", "trimester", "teratogen", "ciprofloxacin", "levofloxacin", "fluoroquinolone", "warfarin", "methotrexate", "isotretinoin", "fetal"),
    ),
)


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _char_ngrams(text: str, n: int = 3) -> Counter:
    cleaned = re.sub(r"\s+", " ", text.lower()).strip()
    if len(cleaned) < n:
        return Counter([cleaned]) if cleaned else Counter()
    return Counter(cleaned[i : i + n] for i in range(len(cleaned) - n + 1))


def _cosine_sim(c1: Counter, c2: Counter) -> float:
    if not c1 or not c2:
        return 0.0
    common = set(c1.keys()) & set(c2.keys())
    dot = sum(c1[k] * c2[k] for k in common)
    n1 = math.sqrt(sum(v * v for v in c1.values()))
    n2 = math.sqrt(sum(v * v for v in c2.values()))
    return dot / (n1 * n2) if n1 > 0 and n2 > 0 else 0.0


class ClinicalRAGService:
    """Hybrid BM25 + Character N-gram Dense Retriever over clinical guidelines."""

    def __init__(self, corpus: tuple[GuidelineChunk, ...] = CLINICAL_CORPUS):
        self.corpus = corpus
        self._doc_tokens: List[List[str]] = [
            _tokenize(f"{c.source} {c.title} {c.quote} {' '.join(c.keywords)}") for c in corpus
        ]
        self._doc_tf: List[Counter] = [Counter(toks) for toks in self._doc_tokens]
        self._doc_ngrams: List[Counter] = [
            _char_ngrams(f"{c.title} {c.quote} {' '.join(c.keywords)}") for c in corpus
        ]
        self._avgdl = sum(len(t) for t in self._doc_tokens) / max(len(self._doc_tokens), 1)
        self._df: Dict[str, int] = {}
        for tf in self._doc_tf:
            for term in tf:
                self._df[term] = self._df.get(term, 0) + 1

    def _bm25_score(self, query_tokens: List[str], doc_idx: int, k1: float = 1.5, b: float = 0.75) -> float:
        n_docs = len(self.corpus)
        dl = len(self._doc_tokens[doc_idx])
        tf_map = self._doc_tf[doc_idx]
        score = 0.0
        for term in set(query_tokens):
            df = self._df.get(term, 0)
            if df == 0:
                continue
            idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
            f = tf_map.get(term, 0)
            if f > 0:
                denom = f + k1 * (1 - b + b * (dl / max(self._avgdl, 1.0)))
                score += idf * ((f * (k1 + 1)) / denom)
        return score

    def _build_query_text(
        self,
        patient: PatientContextSchema,
        medications: List[ValidatedMedicineSchema],
        interactions: List[DrugInteractionSchema],
    ) -> str:
        parts: List[str] = []
        if patient.age >= 65:
            parts.append("elderly geriatric beers falls")
        if patient.age < 16:
            parts.append("pediatric child reye")
        if patient.egfr is not None and patient.egfr < 60:
            parts.append("ckd renal egfr aki")
        if patient.creatinine is not None and patient.creatinine > 1.4:
            parts.append("creatinine renal")
        if patient.hba1c is not None and patient.hba1c >= 6.5:
            parts.append("diabetes hba1c")
        if any("pregnan" in c.lower() or "gestat" in c.lower() or "trimester" in c.lower() for c in (patient.conditions or [])):
            parts.append("pregnancy pregnant teratogen fetal")
        parts.extend(patient.conditions or [])

        for m in medications:
            parts.append(m.brand_name or "")
            parts.append(m.generic_name or "")
            if m.duration_days and m.duration_days > 5:
                parts.append("duration 5 days")
            for issue in m.issues:
                parts.append(issue.code.replace("_", " "))
                parts.append(issue.message)

        for inter in interactions:
            parts.append(f"{inter.drug_a} {inter.drug_b} {inter.clinical_significance or ''}")

        return " ".join(p for p in parts if p)

    def retrieve(
        self,
        patient: PatientContextSchema,
        medications: List[ValidatedMedicineSchema],
        interactions: List[DrugInteractionSchema],
        top_k: int = 4,
    ) -> List[EvidenceCitationSchema]:
        """Return top-K dynamically ranked guideline citations for this patient & regimen."""
        query_text = self._build_query_text(patient, medications, interactions)
        q_tokens = _tokenize(query_text)
        q_ngrams = _char_ngrams(query_text)

        bm25_raw = [self._bm25_score(q_tokens, i) for i in range(len(self.corpus))]
        max_bm25 = max(bm25_raw) if bm25_raw and max(bm25_raw) > 0 else 1.0

        scored = []
        for idx, chunk in enumerate(self.corpus):
            bm25_norm = bm25_raw[idx] / max_bm25
            dense_sim = _cosine_sim(q_ngrams, self._doc_ngrams[idx])
            hybrid = 0.65 * bm25_norm + 0.35 * dense_sim
            scored.append((hybrid, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            EvidenceCitationSchema(
                source=chunk.source,
                title=chunk.title,
                year=chunk.year,
                url=chunk.url,
                quote=chunk.quote,
                relevance_score=round(score, 3),
            )
            for score, chunk in scored[:top_k]
        ]


clinical_rag_service = ClinicalRAGService()
