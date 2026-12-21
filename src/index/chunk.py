"""Split frozen corpus decisions into passages with section labels.

Usage: python -m src.index.chunk data/corpus/corpus.parquet data/index/passages.parquet

A passage is one paragraph (numbering matches reviewer HTML ¶ numbers). Short paragraphs
of the same section are merged forward; long ones are split at sentence boundaries.
Headings and header lines are not indexed as passages.
"""
import re
import sys
from collections import Counter

import pandas as pd

from src.corpus.sections import label_paragraphs, outcome
from src.textutil import split_paragraphs

MIN_CHARS, MAX_CHARS = 200, 1500


def _split_long(p: str) -> list[str]:
    sents = re.split(r"(?<=[.;:])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“(])", p)
    out, cur = [], ""
    for s in sents:
        if cur and len(cur) + len(s) > MAX_CHARS:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def passages_for(row) -> list[dict]:
    paras = split_paragraphs(row.text)
    labels = label_paragraphs(row.text)
    res = outcome(row.text)
    out, buf, buf_start, buf_lab = [], "", None, None

    def flush(end):
        nonlocal buf, buf_start, buf_lab
        if buf:
            for j, piece in enumerate(_split_long(buf) if len(buf) > MAX_CHARS else [buf]):
                out.append({"doc_id": row.doc_id, "para_start": buf_start, "para_end": end,
                            "piece": j, "section": buf_lab, "text": piece})
        buf, buf_start, buf_lab = "", None, None

    for i, (p, lab) in enumerate(zip(paras, labels)):
        is_heading = len(p) < 80 and p.rstrip().endswith(":")
        if lab == "header" or is_heading:
            flush(i - 1)
            continue
        if buf and lab != buf_lab:
            flush(i - 1)
        if not buf:
            buf_start, buf_lab = i, lab
        buf = f"{buf} {p}".strip()
        if len(buf) >= MIN_CHARS:
            flush(i)
    flush(len(paras) - 1)
    for k, ps in enumerate(out):
        ps["passage_id"] = f"{row.doc_id}-{k:03d}"
        ps["outcome"] = res
    return out


def main(corpus_path, out_path):
    df = pd.read_parquet(corpus_path)
    rows = []
    for r in df.itertuples():
        for ps in passages_for(r):
            ps.update(chamber=r.chamber, esas_no=r.esas_no, karar_no=r.karar_no,
                      karar_tarihi=r.karar_tarihi, year=r.year)
            rows.append(ps)
    out = pd.DataFrame(rows)
    out.to_parquet(out_path, index=False)
    print(f"{len(df)} decisions -> {len(out)} passages "
          f"(median {int(out.text.str.len().median())} chars)")
    print("sections:", dict(Counter(out.section).most_common()))
    print("outcomes (per decision):", dict(Counter(out.drop_duplicates('doc_id').outcome)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
