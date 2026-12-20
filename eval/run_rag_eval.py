"""تقييم الاسترجاع على مجموعة مُعلّمة (answerable / unanswerable).

بيقيس:
- precision/recall/F1 لقرار «فيه إجابة ولا لأ» عند الـ threshold الحالي.
- hit@1: نسبة الأسئلة اللي ليها إجابة والـ chunk الصح طلع الأول.
- sweep للـ threshold (0.25 → 0.65) لاختيار العتبة من البيانات، مش بالذوق.
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("DB_PATH", os.path.join(tempfile.gettempdir(), "support_eval.db"))
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config, db, rag  # noqa: E402


def evaluate(cases, threshold):
    tp = fp = fn = tn = hit = 0
    rows = []
    for c in cases:
        cands = rag.index().search(c["q"], k=1)
        row, score = (cands[0][0], cands[0][1]) if cands else (None, 0.0)
        predicted = row is not None and score >= threshold
        truth = c["answerable"]
        ok_chunk = predicted and row["id"] == c["chunk"]
        if predicted and truth:
            tp += 1
            hit += int(ok_chunk)
        elif predicted and not truth:
            fp += 1
        elif not predicted and truth:
            fn += 1
        else:
            tn += 1
        rows.append({"q": c["q"], "score": round(score, 4), "predicted": predicted, "truth": truth,
                     "chunk": row["id"] if row else None, "expected": c["chunk"], "chunk_ok": ok_chunk})
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"threshold": threshold, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3),
            "hit_at_1": f"{hit}/{tp}", "rows": rows}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(ROOT / "eval" / "rag_cases.jsonl"))
    ap.add_argument("--json-out", default=str(ROOT / "eval" / "rag_results.json"))
    ap.add_argument("--md-out", default=str(ROOT / "eval" / "RAG_RESULTS.md"))
    args = ap.parse_args(argv)
    db.ensure_ready()
    cases = [json.loads(l) for l in Path(args.cases).read_text(encoding="utf-8").splitlines() if l.strip()]
    sweep = [evaluate(cases, t / 100) for t in range(25, 70, 5)]
    cur = evaluate(cases, config.RAG_MIN_SCORE)
    best = max(sweep, key=lambda r: (r["f1"], r["precision"]))
    out = {"cases": len(cases), "answerable": sum(c["answerable"] for c in cases),
           "current_threshold": config.RAG_MIN_SCORE, "current": {k: v for k, v in cur.items() if k != "rows"},
           "sweep": [{k: v for k, v in r.items() if k != "rows"} for r in sweep],
           "best_threshold": best["threshold"], "misses": [r for r in cur["rows"] if r["predicted"] != r["truth"]
                                                           or (r["truth"] and not r["chunk_ok"])]}
    Path(args.json_out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    md = [f"# نتائج RAG", "", f"- الحالات: {out['cases']} ({out['answerable']} لها إجابة)",
          f"- العتبة الحالية: {config.RAG_MIN_SCORE} → precision {cur['precision']}, recall {cur['recall']}, F1 {cur['f1']}, hit@1 {cur['hit_at_1']}",
          "", "| threshold | precision | recall | F1 | hit@1 |", "|---|---|---|---|---|"]
    md += [f"| {r['threshold']} | {r['precision']} | {r['recall']} | {r['f1']} | {r['hit_at_1']} |" for r in sweep]
    md += ["", f"أفضل عتبة على البيانات دي: **{best['threshold']}** (F1 {best['f1']})", ""]
    if out["misses"]:
        md += ["## أخطاء الاسترجاع عند العتبة الحالية", ""]
        md += [f"- `{m['q']}` score={m['score']} متوقع={m['expected']} طلع={m['chunk']} (pred={m['predicted']}, truth={m['truth']})"
               for m in out["misses"]]
    Path(args.md_out).write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
