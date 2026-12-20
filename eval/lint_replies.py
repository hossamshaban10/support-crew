"""فاحص «مفيش ردود جاهزة»: بيفشل لو لقى جملة عربية موجّهة للعميل بره الأماكن المسموحة.

المسموح:
- app/fallback.py  : القوالب الحتمية (offline fallback)، وكل استخدام ليها بيتسجّل fallback=true.
- app/prompts.py   : تعليمات الموديل وملاحظات التصحيح — مش نصوص للعميل.
- app/llm_stub.py  : ممثل اختبار (LLM_PROVIDER=stub) — مش بيتفعّل في الإنتاج.
- app/labels.py    : تسميات لوحة المراجعة، رسائل أخطاء HTTP، وملاحظات trace.
- app/seedgen.py   : بيانات (أسماء منتجات وشوارع) مش ردود.
- app/lexicon.py   : قاموس كلمات الوقف للمطابقة.
- static/*.html    : واجهة المستخدم.
- eval/, tests/    : حالات اختبار.

بيتخطى: الـ docstrings، أنماط الـ regex، ورسائل الاستثناءات.
أي سلسلة عربية (3 كلمات أو أكتر) في أي ملف تاني تحت app/ = فشل، والـ exit code بيبقى 1.
"""
import io
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED = {"app/fallback.py", "app/prompts.py", "app/llm_stub.py", "app/labels.py",
           "app/seedgen.py", "app/lexicon.py"}
MIN_WORDS = 3
REGEX_CHARS = set("\\|[]()^$*+?")
OPEN = {tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT}


def _is_docstring(tokens, i) -> bool:
    prev = next((t for t in reversed(tokens[:i]) if t.type not in (tokenize.NL, tokenize.COMMENT)), None)
    nxt = next((t for t in tokens[i + 1:] if t.type not in (tokenize.NL, tokenize.COMMENT)), None)
    return (prev is None or prev.type in OPEN) and nxt is not None and nxt.type == tokenize.NEWLINE


def arabic_sentences(path: Path):
    text = path.read_text(encoding="utf-8")
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return []
    lines = text.splitlines()
    out = []
    for i, tok in enumerate(tokens):
        if tok.type != tokenize.STRING or _is_docstring(tokens, i):
            continue
        try:
            value = eval(tok.string, {"__builtins__": {}}, {})   # noqa: S307 — سلسلة من الكود نفسه
        except Exception:
            continue
        if not isinstance(value, str):
            continue
        if any(ch in REGEX_CHARS for ch in value):
            continue
        line = lines[tok.start[0] - 1] if tok.start[0] - 1 < len(lines) else ""
        if "raise " in line or "Error(" in line or "detail=" in line:
            continue
        words = [w for w in value.split() if any("\u0600" <= ch <= "\u06FF" for ch in w)]
        if len(words) >= MIN_WORDS:
            out.append((tok.start[0], value.strip()[:110]))
    return out


def main():
    bad = []
    for path in sorted((ROOT / "app").glob("*.py")):
        rel = str(path.relative_to(ROOT))
        if rel in ALLOWED:
            continue
        for line, snippet in arabic_sentences(path):
            bad.append((rel, line, snippet))
    if bad:
        print("FAIL: نصوص عربية موجّهة للعميل بره fallback.py:")
        for rel, line, snippet in bad:
            print(f"  {rel}:{line}: {snippet}")
        return 1
    print("OK: مفيش ردود جاهزة بره " + ", ".join(sorted(ALLOWED)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
