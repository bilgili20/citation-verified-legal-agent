"""Quick look at the local Turkish-Law-Documents-700k-clustered parquet shards.

Usage: python scripts/peek_dataset.py data/raw/hf_700k/data
Writes data/raw/sample_2000.parquet (first 2000 Yargıtay rows) next to the shards' parent.
"""
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

data_dir = Path(sys.argv[1])
files = sorted(data_dir.glob("train-*.parquet"))
print(f"{len(files)} shard(s)")

schema = pq.read_schema(files[0])
print("Columns:", schema.names)

# 1) Source distribution (cheap: one small column)
src = Counter()
for f in files:
    src.update(pq.read_table(f, columns=["source"]).column("source").to_pylist())
print("\nSource counts:", dict(src))

# 2) Yargıtay sample + keyword counts over all Yargıtay rows
KW = {
    "fazla mesai": r"fazla\s+mesai",
    "fazla çalışma": r"fazla\s+çalışma",
    "puantaj": r"puantaj",
    "hakkaniyet indirimi": r"hakkaniyet\s+indirim",
}
CHAMBER = re.compile(r"(\d{1,2})\.\s*Hukuk\s+Dairesi|Hukuk\s+Genel\s+Kurulu", re.I)

kw_counts = Counter()
overtime_chambers = Counter()
overtime_years = Counter()
n_ygty = 0
sample = []
cols = ["id", "source", "esasNo", "kararNo", "kararTarihi", "text"]
for f in files:
    for batch in pq.ParquetFile(f).iter_batches(batch_size=20000, columns=cols):
        df = batch.to_pandas()
        df = df[df["source"].str.startswith("ygty")]
        if df.empty:
            continue
        n_ygty += len(df)
        if len(sample) < 2000:
            sample.extend(df.head(2000 - len(sample)).to_dict("records"))
        text = df["text"].str.lower()
        for name, pat in KW.items():
            kw_counts[name] += int(text.str.contains(pat, regex=True).sum())
        ot = df[text.str.contains(KW["fazla mesai"]) | text.str.contains(KW["fazla çalışma"])]
        for t in ot["text"]:
            m = CHAMBER.search(t[:600])
            overtime_chambers[(m.group(0) if m else "unknown")] += 1
        overtime_years.update(ot["kararTarihi"].astype(str).str.extract(r"(\d{4})")[0].fillna("?"))

print(f"\nYargıtay rows: {n_ygty}")
print("Keyword hits (Yargıtay):", dict(kw_counts))
print("\nOvertime ('fazla mesai' or 'fazla çalışma') by chamber, top 10:")
for k, v in overtime_chambers.most_common(10):
    print(f"  {k}: {v}")
print("\nOvertime by decision year:", dict(sorted(overtime_years.items())))

s = pd.DataFrame(sample)
print("\nMissing metadata in sample (%):")
print((s[["esasNo", "kararNo", "kararTarihi"]].replace("", pd.NA).isna().mean() * 100).round(1))
print("\nFirst 3 rows (text truncated):")
for r in sample[:3]:
    print({k: (v[:300] + "…" if k == "text" else v) for k, v in r.items()})

out = data_dir.parent.parent / "sample_2000.parquet"
s.to_parquet(out)
print(f"\nSaved sample to {out}")
