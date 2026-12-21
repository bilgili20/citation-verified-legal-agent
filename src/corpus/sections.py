"""Heuristic section labels for Yargıtay decision paragraphs, plus the decision outcome.

Why: a passage can be the plaintiff's claim, a lower court's reasoning quoted by Yargıtay,
or Yargıtay's own reasoning. Citing a lower-court view that Yargıtay reversed as
"Yargıtay's view" is a support error, so passages carry a section label.

Labels:
  header                künye / "İçtihat Metni" lines
  davaci_iddia          plaintiff's claim summary
  davali_savunma        defendant's answer summary
  ilk_derece            first-instance / local court decision (incl. direnme)
  bam                   regional appellate court (Bölge Adliye Mahkemesi)
  onceki_yargitay       an earlier Yargıtay chamber decision quoted (e.g. in HGK)
  temyiz                appeal statement
  yargitay_gerekce      Yargıtay's own reasoning
  alt_mahkeme_aktarimi  inside the reasoning, but reporting a lower court's view
  sonuc                 operative part (SONUÇ)
  karsi_oy              dissent
  bilinmiyor            could not determine

About 60% of corpus decisions have explicit headings; the rest use opening-phrase rules.
This is a heuristic: report its accuracy on a hand-checked sample.
"""
import re

from src.textutil import split_paragraphs, tr_lower

HEADING_RULES = [
    (r"karşı oy|karsı oy|muhalefet", "karsi_oy"),
    (r"sonuç|hüküm$", "sonuc"),
    (r"bölge adliye", "bam"),
    (r"özel daire|bozma kararı|daire kararı", "onceki_yargitay"),
    (r"direnme", "ilk_derece"),
    (r"ilk derece|yerel mahkeme|mahkeme kararı|yargılama süreci", "ilk_derece"),
    (r"davacı", "davaci_iddia"),
    (r"davalı|savunma", "davali_savunma"),
    (r"temyiz|istinaf", "temyiz"),
    (r"gerekçe|inceleme|uyuşmazlık|ön sorun|değerlendirme|yargıtay kararı", "yargitay_gerekce"),
]

OPENING_RULES = [
    (r"^(davacı|davacılar)\b", "davaci_iddia"),
    (r"^(davalı|davalılar)\b", "davali_savunma"),
    (r"^bölge adliye", "bam"),
    (r"^(mahkemece|yerel mahkeme|ilk derece|mahkeme)", "ilk_derece"),
    (r"^(karar|hüküm)[^.]{0,80}temyiz", "temyiz"),
    (r"^(dairemizce|dosyadaki yazılara|yargıtay|hukuk genel kurulu|.*uyuşmazlık)", "yargitay_gerekce"),
]

QUOTE_MARKS = "“”\""
OUTCOME_ORDER = ["kısmen bozma", "bozma", "düzeltilerek onama", "onama", "bilinmiyor"]


def _heading_label(p: str):
    low = tr_lower(p).strip("*“\"… .()").rstrip(":").strip()
    if not (3 < len(p) < 80 and p.rstrip().endswith(":")):
        return None
    for pat, lab in HEADING_RULES:
        if re.search(pat, low):
            return lab
    return "bilinmiyor"


def label_paragraphs(text: str) -> list[str]:
    paras = split_paragraphs(text)
    labels, current, seen_lower_court = [], "header", False
    for i, p in enumerate(paras):
        low = tr_lower(p.strip("*").strip())
        if i < 2 or low.startswith('"içtihat metni"') or "içtihat metni" in low[:30]:
            labels.append("header")
            continue
        head = _heading_label(p)
        if head:
            current = head
            labels.append(head)
            continue
        if re.search(r"oy(birliğiyle|çokluğuyla) karar verildi", low) or low.startswith("sonuç"):
            labels.append("sonuc")
            current = "sonuc"
            continue
        if re.match(r"^(karşı oy|muhalefet şerhi)", low):
            current = "karsi_oy"
            labels.append("karsi_oy")
            continue
        lab = current
        if current in ("header", "bilinmiyor"):
            for pat, l2 in OPENING_RULES:
                if re.search(pat, low):
                    lab = l2
                    break
            if lab in ("ilk_derece", "bam", "temyiz"):
                seen_lower_court = True
            elif lab in ("header", "bilinmiyor") and seen_lower_court:
                lab = "yargitay_gerekce"
        if lab == "yargitay_gerekce":
            reports_lower = re.match(r"^(ilk derece mahkemesince|bölge adliye mahkemesi|mahkemece|yerel mahkemece)", low)
            if reports_lower and any(q in p for q in QUOTE_MARKS):
                lab = "alt_mahkeme_aktarimi"
        labels.append(lab)
    return labels


def outcome(text: str) -> str:
    tail = tr_lower(text[-1200:])
    boz = bool(re.search(r"bozulmasına|bozularak|bozulması", tail))
    onama = bool(re.search(r"onanmasına|onanarak", tail))
    if re.search(r"düzeltilerek onanmasına|düzeltilmesine", tail) and not boz:
        return "düzeltilerek onama"
    if boz and onama:
        return "kısmen bozma"
    if boz:
        return "bozma"
    if onama:
        return "onama"
    return "bilinmiyor"
