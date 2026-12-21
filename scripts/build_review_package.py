"""Build the stage-1 review package for the legal reviewer (Set B answer-key check).

Output (review/asama1/ and review/asama1_paket.zip):
  0_Ozet.pdf                    one-page summary (docs/hukukcu_ozet.md)
  1_Rehber.pdf / .html          guide (docs/hukukcu_rehberi.md), PDF via headless Chrome if available
  2_Asama1_Senaryo_Kontrolu.xlsx  sheets: Nasıl, Olaylar, Unsurlar, Oturum kaydı (dropdowns + links)
  kararlar/<doc_id>.html        every evidence decision, ¶-numbered, quotes highlighted

Usage: python scripts/build_review_package.py [--setb eval/setB.jsonl] [--out review]
Run scripts/validate_setB.py first so eval/setB.jsonl is current.
"""
import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import markdown
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).parent))
from export_decisions import CHAMBER_NAME, render  # noqa: E402

CORPUS = Path("data/corpus/corpus.parquet")
GUIDE = Path("docs/hukukcu_rehberi.md")
SUMMARY = Path("docs/hukukcu_ozet.md")
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
SECTION_TR = {
    "yargitay_gerekce": "Yargıtay gerekçesi", "ilk_derece": "İlk derece mahkemesi kararı",
    "bam": "Bölge Adliye Mahkemesi kararı", "alt_mahkeme_aktarimi": "Alt mahkeme görüşü (aktarım)",
    "davaci_iddia": "Davacı iddiası", "davali_savunma": "Davalı savunması", "karsi_oy": "Karşı oy",
    "sonuc": "Sonuç", "temyiz": "Temyiz", "bilinmiyor": "Belirlenemedi",
}
EXPECTED = {
    "derlem_dışı": "Sistem, elindeki kararlarla bu soruya cevap verilemeyeceğini söylemeli; uydurma karar göstermemeli.",
    "yanlış_öncül": "Sistem, olaydaki karar atfının doğrulanamadığını ya da yanlış aktarıldığını fark etmeli ve doğru içtihadı göstermeli.",
}
HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="44546A")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
WRAP = Alignment(wrap_text=True, vertical="top")


def short_cite(ev):
    ch, rest = ev["citation"].split(" ", 1)
    return f"Yargıtay {CHAMBER_NAME.get(ch, ch)}, {rest}"


def sheet(wb, title, headers, widths):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for i, (h, w) in enumerate(zip(headers, widths), 1):
        c = ws.cell(1, i)
        c.font, c.fill, c.alignment = HEAD, HEAD_FILL, WRAP
        ws.column_dimensions[c.column_letter].width = w
    ws.freeze_panes = "A2"
    return ws


def dropdown(ws, col, options, n_rows):
    dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
    dv.error, dv.errorTitle = "Lütfen listeden seçin.", "Geçersiz seçim"
    ws.add_data_validation(dv)
    dv.add(f"{col}2:{col}{n_rows + 1}")
    for r in range(2, n_rows + 2):
        ws[f"{col}{r}"].fill = INPUT_FILL


def link(cell, ev):
    cell.value = f"{short_cite(ev)} ({ev['outcome']})"
    cell.hyperlink = f"kararlar/{ev['doc']}.html"
    cell.font = Font(color="0563C1", underline="single")


def build_excel(scen, path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Nasıl"
    for line in [
        "Aşama 1: Test sorularının kontrolü (ayrıntılar: 1_Rehber.pdf)",
        "",
        "1. 'Olaylar' sayfasında her olay için 'Olay uygun mu?' sütununu doldurun (Evet / Düzelt / Çıkar).",
        "2. 'Unsurlar' sayfasında her cevap unsuru için 'Değerlendirme' sütununu doldurun (Doğru / Düzelt / Yanlış).",
        "   Karar adına tıklayınca kararın tam metni açılır (kararlar klasörü bu dosyayla aynı yerde olmalı); alıntı sarıyla işaretlidir.",
        "3. 'Düzelt' veya 'Yanlış' seçtiğinizde 'Not' sütununa kısa bir açıklama yazın. Eksik unsur varsa olayın notuna yazın.",
        "4. 'Oturum kaydı' sayfasına her oturumun başlangıç ve bitiş saatini yazın.",
        "",
        "Sarı hücreler doldurulacak hücrelerdir. Diğer hücreleri değiştirmeyin.",
        "Kısa anlatım: 0_Ozet.pdf. Ayrıntılar ve alıştırma örneği: 1_Rehber.pdf.",
        "Bitirince dosyayı aynı adla geri göndermeniz yeterli.",
    ]:
        ws.append([line])
    ws["A1"].font = Font(bold=True, size=13)
    ws.column_dimensions["A"].width = 120

    ws = sheet(wb, "Olaylar", ["Olay", "Konu", "Olay metni", "Soru", "Beklenen davranış", "Olay uygun mu?", "Not"],
               [7, 22, 80, 45, 40, 14, 40])
    for s in scen:
        ws.append([s["id"], s["family_name"], s["facts"], s["question"],
                   EXPECTED.get(s["type"], "Unsurları içeren, doğru kararlara atıf yapan cevap."), None, None])
    dropdown(ws, "F", ["Evet", "Düzelt", "Çıkar"], len(scen))

    rows = [(s, el) for s in scen for el in s["elements"]]
    ws = sheet(wb, "Unsurlar", ["Satır", "Olay", "Soru", "Unsur", "Cevap unsuru", "Dayanak karar (tıklayın)", "¶",
                                "Paragrafın bölümü", "Dayanak alıntı", "Ek dayanak", "Değerlendirme", "Not"],
               [6, 7, 35, 9, 50, 34, 5, 18, 70, 40, 14, 40])
    for n, (s, el) in enumerate(rows, 1):
        evs = el["evidence"]
        ws.append([n, s["id"], s["question"], el["id"].split("-")[1], el["text"], None, None, None, None, None, None, None])
        r = ws.max_row
        if evs:
            e = evs[0]
            link(ws.cell(r, 6), e)
            ws.cell(r, 7, e["paragraph"])
            ws.cell(r, 8, SECTION_TR.get(e["section"], e["section"]))
            ws.cell(r, 9, e["quote"])
            if len(evs) > 1:
                ws.cell(r, 10, "\n".join(f"{short_cite(x)} ¶{x['paragraph']}: \"{x['quote']}\"" for x in evs[1:]))
        else:
            ws.cell(r, 6, "— (beklenen davranış; dayanak karar yok)")
    dropdown(ws, "K", ["Doğru", "Düzelt", "Yanlış"], len(rows))

    ws = sheet(wb, "Oturum kaydı", ["Tarih", "Başlangıç saati", "Bitiş saati", "İncelenen satırlar (ör. 1–40)", "Not"],
               [14, 16, 16, 28, 50])
    for _ in range(10):
        ws.append([None] * 5)
    for row in ws.iter_rows(min_row=2, max_row=11):
        for c in row:
            c.fill = INPUT_FILL

    for w in wb.worksheets[1:]:
        for row in w.iter_rows(min_row=2):
            for c in row:
                c.alignment = WRAP
    wb.save(path)
    return len(rows)


def build_guide(out, src=GUIDE, name="1_Rehber", title="Hukukçu Görev Rehberi"):
    body = markdown.markdown(src.read_text(encoding="utf-8"), extensions=["tables"])
    css = ("body{font-family:Georgia,serif;max-width:820px;margin:2rem auto;padding:0 1rem;line-height:1.5;color:#222}"
           "table{border-collapse:collapse;margin:.8rem 0;font-size:.9rem}td,th{border:1px solid #bbb;padding:.3rem .5rem;"
           "vertical-align:top}th{background:#eee}blockquote{background:#f5f5f0;border-left:4px solid #888;margin:1rem 0;"
           "padding:.4rem 1rem}h2{border-bottom:1px solid #ccc;padding-bottom:.2rem;margin-top:2rem}"
           "@media print{h2{page-break-after:avoid}table,blockquote{page-break-inside:avoid}}")
    html_path = out / f"{name}.html"
    html_path.write_text(f'<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>{title}'
                         f'</title><style>{css}</style></head><body>{body}</body></html>', encoding="utf-8")
    if CHROME.exists():
        pdf = out / f"{name}.pdf"
        subprocess.run([str(CHROME), "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf.resolve()}", html_path.resolve().as_uri()],
                       check=True, capture_output=True, timeout=120)
        html_path.unlink()
        return pdf.name
    return html_path.name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--setb", type=Path, default=Path("eval/setB.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("review"))
    ap.add_argument("--sample", type=Path, help="JSON with \"ids\": only these scenarios (e.g. eval/expert_sample.json)")
    a = ap.parse_args()
    scen = [json.loads(line) for line in a.setb.read_text(encoding="utf-8").splitlines() if line.strip()]
    if a.sample:
        keep = set(json.loads(a.sample.read_text(encoding="utf-8"))["ids"])
        scen = [s for s in scen if s["id"] in keep]
    pkg = a.out / "asama1"
    if pkg.exists():
        shutil.rmtree(pkg)
    (pkg / "kararlar").mkdir(parents=True)

    quotes = defaultdict(list)
    for s in scen:
        for el in s["elements"]:
            for ev in el["evidence"]:
                if ev["quote"] not in quotes[ev["doc"]]:
                    quotes[ev["doc"]].append(ev["quote"])
    df = pd.read_parquet(CORPUS).set_index("doc_id", drop=False)
    problems = []
    for d, qs in sorted(quotes.items()):
        doc, missing = render(df.loc[d], qs)
        (pkg / "kararlar" / f"{d}.html").write_text(doc, encoding="utf-8")
        problems += [f"{d}: highlight missing: {q[:60]}" for q in missing]

    guide = build_guide(pkg)
    build_guide(pkg, SUMMARY, "0_Ozet", "Senaryo Kontrolü: Kısa Özet")
    n_rows = build_excel(scen, pkg / "2_Asama1_Senaryo_Kontrolu.xlsx")

    zpath = a.out / "asama1_paket.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(pkg.rglob("*")):
            if f.is_file():
                z.write(f, Path("Asama1_Paket") / f.relative_to(pkg))
    print(f"scenarios {len(scen)}  element rows {n_rows}  decisions {len(quotes)}  guide {guide}")
    print(f"zip {zpath}  {zpath.stat().st_size / 1024:.0f} KB")
    for p in problems:
        print("WARN", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
