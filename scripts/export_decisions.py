"""Export corpus decisions as standalone HTML files for the legal reviewer.

Usage:
    python scripts/export_decisions.py data/corpus/corpus.parquet docs/kararlar \
        --ids Y04301 Y01315 Y02710 [--highlights docs/kararlar/highlights_practice.json]

Each file: citation header, provenance note, how to find it on the official site,
numbered paragraphs, section headings in bold, and highlighted quotes (if given).
"""
import argparse
import html
import json
import re
from pathlib import Path

import pandas as pd

DATASET = "erdem-erdem/Turkish-Law-Documents-700k-clustered"
DATASET_REVISION = "76f606deedb89158766d65e8ebfbd52532a8324e"
CHAMBER_NAME = {"9HD": "9. Hukuk Dairesi", "22HD": "22. Hukuk Dairesi",
                "7HD": "7. Hukuk Dairesi", "HGK": "Hukuk Genel Kurulu"}

CSS = """
body{font-family:Georgia,serif;max-width:820px;margin:2rem auto;padding:0 1rem;line-height:1.6;color:#222}
header{border-bottom:2px solid #333;margin-bottom:1.5rem;padding-bottom:1rem}
h1{font-size:1.3rem;margin:0 0 .5rem}
.meta{font-size:.9rem;color:#555}
.box{background:#f5f5f0;border-left:4px solid #888;padding:.6rem 1rem;font-size:.9rem;margin:1rem 0}
.p{display:flex;gap:.8rem;margin:.6rem 0}
.n{color:#999;font-size:.8rem;min-width:2.5rem;text-align:right;padding-top:.2rem}
.sec{font-weight:bold;margin-top:1.4rem}
mark{background:#ffe066;padding:0 .1rem}
"""


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def render(row, quotes):
    """Return (html, missing_quotes). Paragraphs are numbered from 1, same as eval/setB.jsonl."""
    paras = [norm(p) for p in re.split(r"\n\s*\n", row.text) if p.strip()]
    found = {q: False for q in quotes}
    body = []
    for i, p in enumerate(paras):
        p = p.strip("*").strip()
        h = html.escape(p)
        for q in quotes:
            qe = html.escape(norm(q))
            if qe in h:
                h = h.replace(qe, f"<mark>{qe}</mark>")
                found[q] = True
        is_sec = len(p) < 60 and p.endswith(":")
        cls = "p sec" if is_sec else "p"
        body.append(f'<div class="{cls}" id="p{i+1}"><span class="n">¶{i+1}</span><span>{h}</span></div>')

    e_yil, e_no = row.esas_no.split("/")
    k_yil, k_no = row.karar_no.split("/")
    chamber = CHAMBER_NAME.get(row.chamber, row.chamber)
    title = f"Yargıtay {chamber}, {row.esas_no} E., {row.karar_no} K., {row.karar_tarihi}"
    doc = f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><title>{html.escape(title)}</title><style>{CSS}</style></head>
<body><header>
<h1>{html.escape(title)}</h1>
<div class="meta">Proje kimliği: {row.doc_id} · Uzunluk: {row.n_chars} karakter</div>
<div class="box"><b>Kaynak:</b> Bu metin, Yargıtay Karar Arama kaynaklı açık veri setinden alınmıştır
({DATASET}, sürüm {DATASET_REVISION[:8]}, kaynak kimliği {row.source_id}).
Paragraf numaraları (¶) ve sarı işaretler kolaylık için tarafımızdan eklenmiştir; resmî metinde yer almaz.
Sarı ile işaretli kısımlar, değerlendirdiğiniz tablodaki alıntılardır.</div>
<div class="box"><b>Resmî metinle karşılaştırmak isterseniz:</b> karararama.yargitay.gov.tr → Detaylı arama →
Daire: <b>{html.escape(chamber)}</b> · Esas: <b>{e_yil}/{e_no}</b> · Karar: <b>{k_yil}/{k_no}</b>.
Karar tarihi {row.karar_tarihi} olmalıdır.</div>
</header>
{''.join(body)}
</body></html>"""
    return doc, [q for q, ok in found.items() if not ok]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus")
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--ids", nargs="+", required=True)
    ap.add_argument("--highlights", type=Path)
    a = ap.parse_args()
    df = pd.read_parquet(a.corpus).set_index("doc_id", drop=False)
    hl = json.loads(a.highlights.read_text()) if a.highlights else {}
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for did in a.ids:
        doc, missing = render(df.loc[did], hl.get(did, []))
        (a.out_dir / f"{did}.html").write_text(doc, encoding="utf-8")
        status = "OK" if not missing else f"MISSING {len(missing)} quote(s): {missing}"
        print(f"{did}.html  {status}")


if __name__ == "__main__":
    main()
