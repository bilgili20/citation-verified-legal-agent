"""Shared Turkish text helpers (lowercasing, tokenizing, paragraph splitting)."""
import re
import unicodedata

STOPWORDS = set("""
ve veya ile da de ki bu şu o bir için gibi olan olarak ise ama fakat ancak çünkü daha en çok
her hiç ne mi mu mü mı göre kadar sonra önce üzere dair ilişkin yönünden itibaren arasında
tarafından nedeniyle sebebiyle halinde durumunda değil olduğu olduğunu olduğundan olup
""".split())

TOKEN_RE = re.compile(r"[a-zçğıöşü0-9]+")


def tr_lower(s: str) -> str:
    """Lowercase with Turkish dotted/dotless i rules (str.lower() breaks 'İ')."""
    s = unicodedata.normalize("NFC", s)
    return s.replace("İ", "i").replace("I", "ı").lower().replace("i̇", "i")


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()


def split_paragraphs(text: str) -> list[str]:
    """Paragraphs as numbered in the reviewer HTML (¶0, ¶1, ...): blank-line split, non-empty."""
    return [norm_ws(p) for p in re.split(r"\n\s*\n", text) if p.strip()]


def tokenize(text: str, stem: int = 5) -> list[str]:
    """Lowercase, drop stopwords, prefix-stem words to `stem` chars (keeps numbers whole).

    Prefix truncation (first 5 chars) is a simple, strong stemmer for Turkish IR
    (agglutinative suffixes: puantaj, puantajı, puantajlarda -> 'puant').
    """
    out = []
    for tok in TOKEN_RE.findall(tr_lower(text)):
        if tok in STOPWORDS or len(tok) < 2:
            continue
        out.append(tok if tok.isdigit() else tok[:stem])
    return out
