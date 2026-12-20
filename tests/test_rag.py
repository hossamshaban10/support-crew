"""الاسترجاع: قرار «مش لاقي» بالكود، الاقتباس الحرفي، والمجموعة المُعلّمة."""
import json
from pathlib import Path

from app import config, db, rag


def test_retrieval_returns_source_chunk_and_score():
    row, score = rag.retrieve("كام مصاريف الشحن؟")
    assert row is not None and 0 < score <= 1
    assert row["id"].startswith("shipping:") and "50" in row["text"]


def test_unrelated_question_returns_nothing():
    row, score = rag.retrieve("هل بتبيعوا طيارة؟")
    assert row is None


def test_short_question_needs_full_coverage():
    # «فرع» موجود في السياسة، «دبي» لأ: القرار لازم يكون «مش لاقي»
    assert rag.relevant_enough("عندكم فرع في دبي؟", "الفرع الرئيسي في القاهرة، مدينة نصر") is False
    assert rag.relevant_enough("فين الفرع؟", "الفرع الرئيسي في القاهرة، مدينة نصر") is True


def test_verbatim_and_locate_quote():
    row, _ = rag.retrieve("مدة الإرجاع كام؟")
    assert row is not None and "14" in row["text"]
    sentence = rag.split_sentences(row["text"])[0]
    assert rag.verbatim(sentence, row)
    assert rag.verbatim(sentence.replace("أي", "اي"), row)              # بعد التطبيع
    assert rag.locate_quote(sentence.replace("،", ""), row)


def test_answer_must_mention_the_limit():
    assert rag.limit_unanswered("أقصى مدة للإرجاع كام؟", "تقدر ترجّع خلال 14 يوم.")
    assert not rag.limit_unanswered("أقصى مدة للإرجاع كام؟", "أقصى مدة 14 يوم.")


def test_embeddings_are_stored_for_every_chunk():
    con = db.rw()
    try:
        assert con.scalar("SELECT COUNT(*) FROM policy_chunks WHERE embedding IS NULL", (), 0) == 0
    finally:
        con.close()


def test_labelled_set_quality_at_current_threshold():
    path = Path(config.ROOT) / "eval" / "rag_cases.jsonl"
    cases = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    tp = fp = fn = 0
    for c in cases:
        row, score = rag.retrieve(c["q"])
        predicted = row is not None and score >= config.RAG_MIN_SCORE
        if predicted and c["answerable"]:
            tp += 1
        elif predicted and not c["answerable"]:
            fp += 1
        elif not predicted and c["answerable"]:
            fn += 1
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    # أرضية محافظة: مبنقبلش أقل من كده، والأرقام الحقيقية في eval/RAG_RESULTS.md
    assert precision >= 0.85 and recall >= 0.85
