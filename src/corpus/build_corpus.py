"""Build the frozen overtime-proof corpus from Turkish-Law-Documents-700k-clustered.

Usage:
    python src/corpus/build_corpus.py --data-dir data/raw/hf_700k/data --out-dir data/corpus

Filter (decided 2026-12-08):
  1. Yargıtay only (source ygty1/ygty2).
  2. Chamber (parsed from the header line): 9., 22., 7. Hukuk Dairesi or Hukuk Genel Kurulu.
  3. Text mentions overtime ("fazla mesai" / "fazla çalışma") AND a proof term
     (tanık, puantaj, bordro, ispat, hakkaniyet indirimi).
  4. Dedup on (chamber, esasNo, kararNo), then on exact normalized-text hash.
  5. If more than --max-docs remain: stratified random sample by chamber x year (fixed seed).

Outputs in out-dir: corpus.parquet, manifest.csv, stats.json
"""
import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

DATASET = "erdem-erdem/Turkish-Law-Documents-700k-clustered"
DATASET_REVISION = "76f606deedb89158766d65e8ebfbd52532a8324e"

HEADER_CHAMBER = re.compile(r"^\W*(?:(\d{1,2})\.\s*Hukuk\s+Dairesi|(Hukuk\s+Genel\s+Kurulu))", re.I)
KEEP_CHAMBERS = {"9HD", "22HD", "7HD", "HGK"}
OVERTIME = re.compile(r"fazla\s+(?:mesai|çalışma)")
PROOF = re.compile(r"tanık|puantaj|bordro|ispat|hakkaniyet\s+indirim")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def chamber_of(text: str):
    m = HEADER_CHAMBER.search(text[:200])
    if not m:
        return None
    return f"{m.group(1)}HD" if m.group(1) else "HGK"


def year_of(date: str) -> str:
    m = re.search(r"(\d{4})", date or "")
    return m.group(1) if m else "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--max-docs", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    files = sorted(args.data_dir.glob("train-*.parquet"))
    cols = ["id", "source", "esasNo", "kararNo", "kararTarihi", "text"]
    funnel = Counter()
    kept = []
    for f in files:
        for batch in pq.ParquetFile(f).iter_batches(batch_size=20000, columns=cols):
            df = batch.to_pandas()
            funnel["all_rows"] += len(df)
            df = df[df["source"].str.startswith("ygty")]
            funnel["yargitay"] += len(df)
            df = df.assign(chamber=df["text"].map(chamber_of))
            df = df[df["chamber"].isin(KEEP_CHAMBERS)]
            funnel["target_chambers"] += len(df)
            low = df["text"].str.lower()
            df = df[low.str.contains(OVERTIME)]
            funnel["overtime_mention"] += len(df)
            df = df[df["text"].str.lower().str.contains(PROOF)]
            funnel["overtime_and_proof"] += len(df)
            kept.append(df)

    df = pd.concat(kept, ignore_index=True)
    df["text"] = df["text"].map(normalize)
    df["sha256"] = df["text"].map(lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest())

    df = df.drop_duplicates(subset=["chamber", "esasNo", "kararNo"])
    funnel["after_dedup_identifier"] = len(df)
    df = df.drop_duplicates(subset=["sha256"])
    funnel["after_dedup_text"] = len(df)

    df["year"] = df["kararTarihi"].map(year_of)
    if len(df) > args.max_docs:
        frac = args.max_docs / len(df)
        parts = [g.sample(n=max(1, round(len(g) * frac)), random_state=args.seed)
                 for _, g in df.groupby(["chamber", "year"], sort=True)]
        df = pd.concat(parts)
        if len(df) > args.max_docs:
            df = df.sample(n=args.max_docs, random_state=args.seed)
    funnel["final"] = len(df)

    df["_date"] = pd.to_datetime(df["kararTarihi"], format="%d.%m.%Y", errors="coerce")
    df = df.sort_values(["_date", "chamber", "esasNo", "kararNo"]).reset_index(drop=True)
    df["doc_id"] = [f"Y{i:05d}" for i in range(len(df))]
    df = df.rename(columns={"id": "source_id", "esasNo": "esas_no", "kararNo": "karar_no",
                            "kararTarihi": "karar_tarihi"})
    df["n_chars"] = df["text"].str.len()
    cols_out = ["doc_id", "source", "source_id", "chamber", "esas_no", "karar_no",
                "karar_tarihi", "year", "sha256", "n_chars", "text"]
    df = df[cols_out]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(args.out_dir / "corpus.parquet", index=False)
    df.drop(columns=["text"]).to_csv(args.out_dir / "manifest.csv", index=False)

    stats = {
        "dataset": DATASET,
        "dataset_revision": DATASET_REVISION,
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seed": args.seed,
        "max_docs": args.max_docs,
        "filter": {"chambers": sorted(KEEP_CHAMBERS), "overtime": OVERTIME.pattern,
                   "proof": PROOF.pattern},
        "funnel": dict(funnel),
        "by_chamber": df["chamber"].value_counts().to_dict(),
        "by_year": dict(sorted(df["year"].value_counts().to_dict().items())),
        "unparsed_dates": int(pd.to_datetime(df["karar_tarihi"], format="%d.%m.%Y",
                                             errors="coerce").isna().sum()),
        "chars": {"median": int(df["n_chars"].median()), "min": int(df["n_chars"].min()),
                  "max": int(df["n_chars"].max())},
        "corpus_sha256": hashlib.sha256("".join(df["sha256"]).encode()).hexdigest(),
    }
    (args.out_dir / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2))
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
