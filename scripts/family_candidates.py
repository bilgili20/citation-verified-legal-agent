"""Find candidate decisions and best-matching paragraphs for each Set B scenario family.

Usage: python scripts/family_candidates.py data/corpus/corpus.parquet [top_k]
Keyword (regex) scoring only; no index needed. Output is for the author to pick gold evidence.
"""
import re
import sys

import pandas as pd

FAMILIES = {
    "F1_ispat_yuku": [r"ispat yükü(nün)? (davacı )?işçi", r"her türlü delil", r"fazla çalışma yaptığını ispat"],
    "F2_tanik_degerlendirme": [r"görgüye dayal", r"aynı dönemde çalış", r"tanık beyanlar"],
    "F3_husumetli_tanik": [r"husumet", r"aynı işverene karşı dava", r"davası bulunan tanık", r"davalı işverene karşı dava"],
    "F4_bordro_ihtirazi_kayit": [r"ihtirazi kayıt", r"imzalı bordro", r"bordrolarda fazla (mesai|çalışma)", r"tahakkuk"],
    "F5_puantaj_kayit": [r"puantaj", r"giriş[- ]çıkış kayıt", r"işyeri kayıtları"],
    "F6_hakkaniyet_indirimi": [r"hakkaniyet indirimi", r"takdiri indirim", r"hakkaniyete uygun"],
    "F7_ucrete_dahil_270": [r"270 saat", r"ücrete dahil", r"fazla çalışmanın ücrete dahil"],
    "F8_ust_duzey_yonetici": [r"üst düzey yönetici", r"çalışma saatlerini kendisi", r"yönetici konumunda"],
    "F9_ara_dinlenme_45": [r"ara dinlenme", r"haftalık 45 saat", r"45 saati aşan"],
    "F10_vardiya_ozel": [r"12 saat çalış", r"24 saat (çalış|dinlen)", r"takograf", r"güvenlik görevlisi", r"vardiya"],
    "F11_zamanasimi": [r"zamanaşımı", r"beş yıllık zamanaşımı", r"5 yıllık zamanaşımı"],
}
OVERTIME = r"fazla (?:mesai|çalışma)"


def tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def best_paragraph(text: str, pats):
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 120]
    scored = [(sum(len(re.findall(p, tr_lower(x))) for p in pats), x) for x in paras]
    scored.sort(key=lambda t: -t[0])
    return scored[0] if scored else (0, "")


def main():
    df = pd.read_parquet(sys.argv[1])
    k = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    low = df["text"].map(tr_lower)
    ot = low.str.count(OVERTIME)
    for fam, pats in FAMILIES.items():
        score = sum(low.str.count(p) for p in pats)
        cand = df.assign(score=score, ot=ot)
        cand = cand[(cand.ot >= 3) & (cand.score >= 2)].sort_values("score", ascending=False)
        print(f"\n=== {fam}: {len(cand)} candidates ===")
        for _, r in cand.head(k).iterrows():
            s, para = best_paragraph(r.text, pats)
            para = re.sub(r"\s+", " ", para)
            print(f"[{r.doc_id}] {r.chamber} {r.esas_no} E. {r.karar_no} K. {r.karar_tarihi} (score {r.score})")
            print("   ", para[:700])


if __name__ == "__main__":
    main()
