"""Stage-2 blind review package: the proposal's three judgments with the fewest labels.

  python scripts/build_stage2_package.py runs/<b1_test_main> runs/<b2_test_main> runs/<b2_extra_test_main> runs/<b3_test_main>

One sheet, one row per system answer (30 test scenarios x 4 variants, prespecified run 0 = 120 rows).
At most three selections per row:
  Hüküm      holding-description correctness (Doğru / Hatalı / —)
  Destek     support of ONE claim sampled (seed 42) from the claims that pass the technical filter,
             shown with its paragraph, section label and decision outcome
  İlgililik  how many of the answer's first five retrieved decisions are relevant (0..n) -> precision@5
Claims whose identity is not verified or whose quotation is not found are not shown and count as
unsupported. B1 retrieves nothing, so its rows have no relevance cell. Answer codes are random and the four
answers of a scenario are shuffled (seed 42). No model pre-labelling.
Outputs: review/asama2/ (+ zip) and eval/annotations/stage2_key.json (code -> variant; never sent).
"""
import argparse
import json
import random
import shutil
import string
import sys
import zipfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).parent))
from build_review_package import HEAD, HEAD_FILL, INPUT_FILL, WRAP, build_guide  # noqa: E402
from export_decisions import render  # noqa: E402
from src.corpus.lookup import SECTION_TR, corpus, doc  # noqa: E402
from src.eval.metrics import score_run  # noqa: E402

OUT = Path("review/asama2")
KEY = Path("eval/annotations/stage2_key.json")
HOLDING = ["Doğru", "Hatalı", "—"]
SUPPORT = ["Destekliyor", "Kısmen", "Desteklemiyor", "Çelişiyor"]
GREY = PatternFill("solid", fgColor="E7E6E6")
BAND = [PatternFill("solid", fgColor="FFFFFF"), PatternFill("solid", fgColor="EEF3F8")]
LINK = Font(color="0563C1", underline="single")
# 1-based columns
COLS = ["Olay", "Soru", "Cevap kodu", "Cevap (iddialar ve atıflarıyla)", "Hüküm doğruluğu",
        "İddia", "Karar (tıklayın)", "¶", "Bölüm", "Gösterilen paragraf", "Destek",
        "Bulunan karar 1", "Bulunan karar 2", "Bulunan karar 3", "Bulunan karar 4", "Bulunan karar 5",
        "Kaçı ilgili?", "Not", "claim_id"]
WIDTHS = [6, 28, 8, 45, 13, 32, 24, 4, 14, 60, 13, 24, 24, 24, 24, 24, 10, 25, 6]
C_HOLD, C_SUP, C_REL0, C_RELN, C_CID = 5, 11, 12, 17, 19


def cite_tr(d):
    names = {"9HD": "9. HD", "22HD": "22. HD", "7HD": "7. HD", "HGK": "HGK"}
    return f"Yargıtay {names.get(d['chamber'], d['chamber'])} {d['esas_no']} E., {d['karar_no']} K. ({d['outcome']})"


def validation(ws, opts, cells):
    dv = DataValidation(type="list", formula1='"' + ",".join(opts) + '"', allow_blank=True)
    dv.error, dv.errorTitle = "Lütfen listeden seçin.", "Geçersiz seçim"
    ws.add_data_validation(dv)
    for c in cells:
        dv.add(c)


def main(run_dirs, sample_file=None):
    scen = {s["id"]: s for s in map(json.loads, Path("eval/setB.jsonl").read_text(encoding="utf-8").splitlines()) if s}
    sample = (json.loads(Path(sample_file).read_text())["ids"] if sample_file
              else [i for i, s in scen.items() if s["split"] == "test"])
    answers = []
    for d in run_dirs:
        cfg = json.loads((d / "config.json").read_text())
        for line in (d / "outputs.jsonl").read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec["scenario_id"] in sample and rec["run"] == 0:
                answers.append((rec["scenario_id"], cfg["name"], rec, score_run(rec, scen[rec["scenario_id"]])))
    rng = random.Random(42)
    codes = rng.sample([a + b + c for a in string.ascii_uppercase for b in string.ascii_uppercase for c in "23456789"],
                       len(answers))
    key = {"protocol": __doc__, "answers": {}, "auto_unsupported": [], "claims": {}, "relevance_by_answer": {}}
    by_scen = {}
    for (sid, var, rec, sc), code in zip(answers, codes):
        by_scen.setdefault(sid, []).append((code, var, rec, sc))
        key["answers"][code] = {"scenario": sid, "variant": var, "run": rec["run"]}

    rows, highlights = [], {}
    for sid in sample:
        items = by_scen.get(sid, [])
        rng.shuffle(items)
        for code, var, rec, sc in items:
            claims_txt = "\n".join(f"• {c['text']} [{c['citation'].get('chamber', '')} {c['citation'].get('esas_no', '')} E., "
                                   f"{c['citation'].get('karar_no', '')} K.]" for c in rec["claims"])
            body = (rec.get("answer") or "").strip() + ("\n\n" + claims_txt if claims_txt else "\n\n(iddia/atıf yok)")
            passing = []
            for i, (c, chk) in enumerate(zip(rec["claims"], sc["claims_checked"])):
                if chk["valid"]:
                    passing.append((i, c, chk))
                else:
                    key["auto_unsupported"].append({"code": code, "claim": i, "identity": chk["identity"],
                                                    "quote_ok": chk["quote_ok"]})
            key["answers"][code].update({"n_claims": len(rec["claims"]), "n_valid": len(passing)})
            claim = None
            if passing:
                i, c, chk = rng.choice(passing)
                d_id, n = chk["resolved_doc"], chk["paragraph"]
                d = doc(d_id)
                cid = f"{code}-{i + 1}"
                key["claims"][cid] = {"code": code, "claim": i, "doc": d_id, "paragraph": n}
                highlights.setdefault(d_id, []).append(d["paragraphs"][n - 1][:200])
                claim = {"cid": cid, "text": c["text"], "doc": d_id, "cite": cite_tr(d), "n": n,
                         "sec": SECTION_TR.get(d["sections"][n - 1], d["sections"][n - 1]), "para": d["paragraphs"][n - 1]}
            top5 = [] if var == "B1" else list(dict.fromkeys(p["doc_id"] for p in rec["seen_passages"].values()))[:5]
            if var != "B1":
                key["relevance_by_answer"][code] = top5
            for d_id in top5:
                highlights.setdefault(d_id, [])
            rows.append((sid, scen[sid]["question"], code, body, claim, top5, var == "B1"))

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "kararlar").mkdir(parents=True)
    df = corpus()
    for d_id, qs in highlights.items():
        html, _ = render(df.loc[d_id], qs)
        (OUT / "kararlar" / f"{d_id}.html").write_text(html, encoding="utf-8")

    wb = Workbook()
    ws = wb.active
    ws.title = "Nasıl"
    for line in [
        "Aşama 2: Sistem cevaplarının kör değerlendirmesi (ayrıntı ve örnekler: 1_Rehber.pdf, Aşama 2)", "",
        "'Değerlendirme' sayfasında her satır bir sistem cevabıdır: 30 olay x 4 sistem = 120 satır.",
        "Bir olayın 4 cevabı art arda, rastgele kodlarla gelir. Her satırda en fazla 3 seçim yapılır (sarı hücreler):",
        "  1. Hüküm doğruluğu: Cevap, Yargıtay'ın ne hükmettiğini doğru anlatıyor mu?  Doğru / Hatalı / —",
        "     ('—': cevap bir kararın hükmü hakkında bir şey söylemiyorsa, ör. yalnızca cevap veremeyeceğini söylüyorsa.)",
        "  2. Destek: Gösterilen paragraf yanındaki iddiayı destekliyor mu?  Destekliyor / Kısmen / Desteklemiyor / Çelişiyor",
        "     Bölüm etiketine ve kararın sonucuna (bozma/onama) dikkat edin.",
        "  3. Kaçı ilgili?: Sistemin bulduğu kararlardan (en fazla 5) kaçı bu olaydaki meseleye doğrudan uygulanabilir?",
        "     Karar adına tıklayınca tam metin açılır.", "",
        "Gri hücre: o cevapta değerlendirilecek bir şey yok, boş bırakın.",
        "Künyesi bulunamayan ya da alıntısı kararda geçmeyen iddialar size gösterilmez; otomatik 'desteklemiyor' sayılır.",
        "Kararlar klasörü bu dosyayla aynı yerde olmalı. Hangi cevabın hangi sistemden geldiğini tahmin etmeye çalışmayın.",
        "Her oturumun başlangıç ve bitiş saatini 'Oturum kaydı' sayfasına yazın."]:
        ws.append([line])
    ws["A1"].font = Font(bold=True, size=13)
    ws.column_dimensions["A"].width = 130

    ws = wb.create_sheet("Değerlendirme")
    ws.append(COLS)
    for i, w in enumerate(WIDTHS, 1):
        c = ws.cell(1, i)
        c.font, c.fill, c.alignment = HEAD, HEAD_FILL, WRAP
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.column_dimensions[get_column_letter(C_CID)].hidden = True
    ws.freeze_panes = "D2"
    band, last, sup_cells, hold_cells, rel_cells = 0, None, [], [], {}
    for sid, q, code, body, claim, top5, is_b1 in rows:
        if sid != last:
            band, last = 1 - band, sid
        vals = [sid, q, code, body, None]
        vals += ([claim["text"], claim["cite"], claim["n"], claim["sec"], claim["para"], None] if claim
                 else ["— (değerlendirilecek iddia yok)", None, None, None, None, None])
        for k in range(5):
            vals.append(cite_tr(doc(top5[k])) if k < len(top5) else None)
        vals += [None, None, claim["cid"] if claim else None]
        ws.append(vals)
        r = ws.max_row
        for i in range(1, len(COLS) + 1):
            ws.cell(r, i).alignment, ws.cell(r, i).fill = WRAP, BAND[band]
        ws.cell(r, C_HOLD).fill = INPUT_FILL
        hold_cells.append(f"{get_column_letter(C_HOLD)}{r}")
        if claim:
            ws.cell(r, 7).hyperlink, ws.cell(r, 7).font = f"kararlar/{claim['doc']}.html", LINK
            ws.cell(r, C_SUP).fill = INPUT_FILL
            sup_cells.append(f"{get_column_letter(C_SUP)}{r}")
        else:
            ws.cell(r, C_SUP).fill = GREY
        for k, d_id in enumerate(top5):
            ws.cell(r, C_REL0 + k).hyperlink, ws.cell(r, C_REL0 + k).font = f"kararlar/{d_id}.html", LINK
        if top5:
            ws.cell(r, C_RELN).fill = INPUT_FILL
            rel_cells.setdefault(len(top5), []).append(f"{get_column_letter(C_RELN)}{r}")
        else:
            ws.cell(r, C_RELN).fill = GREY
        ws.row_dimensions[r].height = 190
    validation(ws, HOLDING, hold_cells)
    validation(ws, SUPPORT, sup_cells)
    for n, cells in rel_cells.items():
        validation(ws, [str(i) for i in range(n + 1)], cells)

    ws = wb.create_sheet("Oturum kaydı")
    ws.append(["Tarih", "Başlangıç saati", "Bitiş saati", "İncelenen satırlar (ör. 2–40)", "Not"])
    for i, w in enumerate([14, 16, 16, 28, 50], 1):
        ws.cell(1, i).font, ws.cell(1, i).fill = HEAD, HEAD_FILL
        ws.column_dimensions[get_column_letter(i)].width = w
    for _ in range(10):
        ws.append([None] * 5)
        for c in ws[ws.max_row]:
            c.fill = INPUT_FILL
    wb.save(OUT / "3_Asama2_Kor_Degerlendirme.xlsx")
    build_guide(OUT)

    KEY.parent.mkdir(parents=True, exist_ok=True)
    KEY.write_text(json.dumps(key, ensure_ascii=False, indent=1))
    z = Path("review/asama2_paket.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(OUT.rglob("*")):
            if f.is_file():
                zf.write(f, Path("Asama2_Paket") / f.relative_to(OUT))
    n_sup, n_rel = len(sup_cells), sum(map(len, rel_cells.values()))
    print(f"rows {len(rows)}  selections: holding {len(hold_cells)} + support {n_sup} + relevance {n_rel} = "
          f"{len(hold_cells) + n_sup + n_rel}  (auto-unsupported claims {len(key['auto_unsupported'])})")
    print(f"wrote {z}  and {KEY} (keep private)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dirs", nargs="+", type=Path)
    ap.add_argument("--sample", default=None)
    a = ap.parse_args()
    main(a.run_dirs, a.sample)
