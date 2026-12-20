"""Policy RAG: استرجاع بنتيجة (score) ومرجع الـ chunk نفسه، وقرار «مش لاقي» بالكود.

الاسترجاع هجين:
  1) مطابقة لفظية: تغطية n-grams (موزونة IDF) + تغطية كلمات السؤال (بمرادفات اللهجة من حقل keywords).
  2) تشابه متجهات: hash-embedder بيضاوي (من غير أي مكتبة) أو multilingual-e5-small لو EMBEDDER=e5.
  3) على Postgres مع pgvector: أقرب جيران بـ <=> من الداتابيز نفسها.

ليه الاتنين؟ الاسترجاع اللفظي وحده بيجيب false positives على أسئلة قصيرة،
والمتجهات وحدها بتخلط chunks متشابهة في الموضوع. النتيجة النهائية = خليط موزون،
والـ threshold اتظبط على مجموعة مُعلّمة (answerable/unanswerable) في eval/rag_cases.jsonl.
"""
import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass

from . import config, db
from .guards import norm_ar

from .lexicon import STOPWORDS as _STOP


@dataclass
class Chunk:
    id: str
    doc: str
    title: str
    text: str
    keywords: str = ""


def load_chunks():
    """يقرأ data/policies/*.md. كل قسم ## = chunk. سطر «كلمات:» = مرادفات للفهرسة بس (مش بتتعرض)."""
    chunks = []
    for f in sorted(config.POLICY_DIR.glob("*.md")):
        title, body, kws = None, [], []

        def flush():
            if title and body:
                chunks.append(Chunk(f"{f.stem}:{len(chunks)}", f.stem, title, " ".join(body), " ".join(kws)))
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                flush()
                title, body, kws = line[3:].strip(), [], []
            elif line.startswith("كلمات:"):
                kws.append(line[6:].strip())
            elif line.strip() and not line.startswith("#"):
                body.append(line.strip())
        flush()
    return chunks


# ------------------------------------------------------------------ التطبيع والكلمات
def words(text: str):
    out = []
    for w in re.findall(r"[a-z0-9\u0621-\u064A]+", norm_ar(text)):
        if w.isdigit():
            continue
        if w.startswith("ال") and len(w) > 4:
            w = w[2:]
        elif w.startswith("لل") and len(w) > 4:
            w = w[2:]
        if len(w) > 1 and w not in _STOP:
            out.append(w)
    return out


def _bare(w: str) -> str:
    """المضارع المصري (بياخد/بترجع/بتشتغل) = ياخد/ترجع/تشتغل."""
    return w[1:] if len(w) > 3 and w.startswith("ب") else w


def _word_match(w: str, chunk_words: set) -> bool:
    if w in chunk_words or _bare(w) in chunk_words:
        return True
    w = _bare(w)
    if len(w) < 4:
        return False
    return any(len(v) >= 4 and (v.startswith(w) or w.startswith(v)) for v in chunk_words)


def _grams(ws):
    g = Counter()
    for w in ws:
        for i in range(max(len(w) - 2, 1)):
            g[w[i:i + 3]] += 1
    return g


# ------------------------------------------------------------------ المتجهات
def _hash_vec(text: str, dim: int = None):
    """embedding بيضاوي حتمي: hash للكلمات وn-grams الحروف بإشارة، ثم تطبيع L2.
       مش موديل مدرَّب، بس بيدي تشابه دلالي جزئي (مشاركة جذور وسوابق) بدون أي اعتمادية."""
    dim = dim or config.EMBED_DIM
    v = [0.0] * dim
    ws = words(text)
    feats = Counter(ws + [w[i:i + 4] for w in ws for i in range(max(len(w) - 3, 1))])
    for f, tf in feats.items():
        h = int.from_bytes(hashlib.blake2b(f.encode("utf-8"), digest_size=8).digest(), "big")
        idx, sign = h % dim, (1.0 if (h >> 63) & 1 else -1.0)
        v[idx] += sign * (1.0 + math.log(tf))
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


_e5 = None


def _e5_model():
    global _e5
    if _e5 is None:
        from sentence_transformers import SentenceTransformer  # اختياري تماماً
        _e5 = SentenceTransformer("intfloat/multilingual-e5-small")
    return _e5


def embed_document(text: str):
    if config.EMBEDDER == "e5":
        try:
            return [float(x) for x in _e5_model().encode(f"passage: {text}", normalize_embeddings=True)]
        except Exception:
            pass
    return _hash_vec(text)


def embed_query(text: str):
    if config.EMBEDDER == "e5":
        try:
            return [float(x) for x in _e5_model().encode(f"query: {text}", normalize_embeddings=True)]
        except Exception:
            pass
    return _hash_vec(text)


def cosine(a, b) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


# ------------------------------------------------------------------ الفهرسة والبحث
class Retriever:
    def __init__(self, rows):
        self.rows = rows
        docs = [_grams(words(f"{r['title']} {r['keywords']} {r['text']}")) for r in rows]
        df = Counter()
        for d in docs:
            df.update(d.keys())
        n = max(len(docs), 1)
        self.idf = {g: math.log((n + 1) / (c + 1)) + 1 for g, c in df.items()}
        self.grams = docs
        self.wordsets = [set(words(f"{r['title']} {r['keywords']} {r['text']}")) for r in rows]
        self.titlesets = [set(words(r["title"])) for r in rows]
        self.vecs = []
        for r in rows:
            raw = r.get("embedding")
            try:
                self.vecs.append(json.loads(raw) if raw else embed_document(f"{r['title']} {r['keywords']} {r['text']}"))
            except Exception:
                self.vecs.append(embed_document(f"{r['title']} {r['keywords']} {r['text']}"))

    def lexical(self, query: str, i: int) -> float:
        qw = words(query)
        if not qw:
            qw = [w for w in re.findall(r"[a-z0-9\u0621-\u064A]+", norm_ar(query)) if len(w) > 1]
        qg = _grams(qw)
        total = sum(self.idf.get(g, 1.0) for g in qg) or 1.0
        hit = sum(self.idf.get(g, 1.0) for g in qg if g in self.grams[i])
        gram_cov = hit / total
        word_cov = sum(1 for w in qw if _word_match(w, self.wordsets[i])) / (len(qw) or 1)
        # عنوان الـ chunk إشارة مساعدة (وزن صغير: جرّبنا 0.15 وقلّل الـ precision)
        title_cov = sum(1 for w in qw if _word_match(w, self.titlesets[i])) / (len(qw) or 1)
        return min(1.0, min(gram_cov, word_cov) + 0.05 * title_cov)

    def search(self, query: str, k: int = 8):
        """يرجّع [(row, score)] مرتبة. النتيجة = خليط لفظي/متجهي حسب نوع الـ embedder."""
        qv = embed_query(query)
        w_lex, w_vec = (0.35, 0.65) if config.EMBEDDER == "e5" else (0.75, 0.25)
        scored = []
        for i, r in enumerate(self.rows):
            lex = self.lexical(query, i)
            cos = max(0.0, cosine(qv, self.vecs[i]))
            scored.append((r, w_lex * lex + w_vec * cos, lex, cos))
        scored.sort(key=lambda x: -x[1])
        return scored[:k]


_index = None


def index() -> Retriever:
    global _index
    if _index is None:
        rows = db.policy_rows()
        if not rows:
            db.index_policies()
            rows = db.policy_rows()
        _index = Retriever(rows)
    return _index


def reload_index():
    global _index
    _index = None
    return index()


def retrieve(query: str):
    """يرجّع (row أو None, score). None لو أقل من الـ threshold — قرار الكود، مش قرار موديل."""
    cands = index().search(query, k=1)
    if not cands:
        return None, 0.0
    row, score, lex, cos = cands[0]
    if score < config.RAG_MIN_SCORE:
        return None, round(score, 4)
    return row, round(score, 4)


# ------------------------------------------------------------------ استخراج الإجابة
_SENT_SPLIT = re.compile(r"(?<=[.!؟?])\s+|\n+")
MIN_ANSWER_COVERAGE = 0.5
MIN_QUOTE_COVERAGE = 0.6


def split_sentences(text: str):
    return [s.strip() for s in _SENT_SPLIT.split(text or "") if s and s.strip()]


def coverage(question: str, sentence: str, keywords: str = "") -> float:
    qw = words(question)
    if not qw:
        return 0.0
    sw = set(words(sentence)) | set(words(keywords or ""))
    return sum(1 for w in qw if _word_match(w, sw)) / len(qw)


def relevant_enough(question: str, sentence: str, keywords: str = "") -> bool:
    """سؤال قصير = محدد: لازم كل كلمات المحتوى تتطابق، مش نصها.
       («عندكم فرع في دبي؟» متطابقش «الفرع الرئيسي في القاهرة» لأن دبي مش موجودة)."""
    cov = coverage(question, sentence, keywords)
    qw = words(question)
    need = 1.0 if len(qw) <= 2 else 0.6
    return cov >= need


def extract_answer(question: str, chunk, min_cov: float = MIN_ANSWER_COVERAGE):
    best, best_cov = None, 0.0
    for s in split_sentences(chunk["text"]):
        c = coverage(question, s, chunk.get("keywords") or "")
        if c > best_cov:
            best, best_cov = s, c
    if best is None or best_cov < min_cov:
        return None, round(best_cov, 2)
    return best, round(best_cov, 2)


def locate_quote(quote: str, chunk, min_cov: float = MIN_QUOTE_COVERAGE):
    if not quote:
        return None
    best, best_cov = None, 0.0
    for s in split_sentences(chunk["text"]):
        c = coverage(quote, s)
        if c > best_cov:
            best, best_cov = s, c
    return best if best_cov >= min_cov else None


def verbatim(quote: str, chunk) -> bool:
    q = norm_ar(quote or "").strip()
    return bool(q) and q in norm_ar(chunk["text"])


_LIMIT_Q = re.compile(r"(اقصي|اقصى|اقل|اكتر|الحد|حد اقصي|حد ادني|maximum|minimum)")


def limit_unanswered(question: str, answer: str) -> bool:
    q, a = norm_ar(question), norm_ar(answer)
    return bool(_LIMIT_Q.search(q)) and not _LIMIT_Q.search(a)
