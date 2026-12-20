"""طبقة قاعدة البيانات: SQLite محلياً و Postgres في الإنتاج، بنفس مسار الكود.

الواجهة: conn.execute(sql بـ ? placeholders, params) — ولو Postgres بنحوّل الـ ? لـ %s.
المعاملات (transactions) صريحة: begin / commit / rollback. مفيش ORM بيخفي المعاملة.
اتصال القراءة فقط: SQLite mode=ro + query_only، و Postgres BEGIN READ ONLY —
ده اللي بيمنع أي Agent يكتب في الداتابيز حتى لو الكود بتاعه غلط.
"""
import datetime
import json
import sqlite3
import threading
from pathlib import Path

from . import config

SCHEMA = config.ROOT / "data" / "schema.sql"

# نسخة المخطط. أي تغيير في data/schema.sql يزوّد الرقم ده، والتحقق تحت بيقارن الأعمدة الفعلية.
SCHEMA_VERSION = 2

# أعمدة لازم تكون موجودة. ملف قاعدة قديم (v1.2) بيخلي CREATE TABLE IF NOT EXISTS يعدّي،
# وبعدين أي استعلام يقع بـ "no such column" وسط الشغل — ده اللي بنمنعه هنا برسالة واضحة.
REQUIRED_COLUMNS = {
    "customers": ("id", "name", "phone"),
    "orders": ("id", "customer_id", "status", "placed_at", "event_date", "total", "payment_method"),
    "policy_chunks": ("id", "doc", "title", "text", "embedding"),
}


class SchemaTooOld(RuntimeError):
    """قاعدة البيانات ملفها قديم (مخطط v1.2) — محتاجة تتمسح وتتبني من جديد."""


# مسار قاعدة مختلف لكل thread: الـ eval المتوازي بيشغل كل عامل على نسخة لوحده.
_local = threading.local()


def db_path() -> str:
    return getattr(_local, "path", None) or config.DB_PATH


def use_db_path(path) -> None:
    """تجاوز مسار القاعدة للـ thread الحالي (None = ارجع للمسار الأساسي)."""
    _local.path = path

# ترتيب الحذف (الأبناء قبل الآباء)
TABLES = [
    "shipment_events", "shipments", "order_items", "orders", "addresses", "products", "categories",
    "customers", "policy_chunks", "sessions", "conversation_turns", "approvals", "decisions",
    "refunds", "outbox", "escalations", "traces", "audit_log", "link_attempts", "historical_cases",
]
# الجداول اللي بتتمسح بين حالات الـ eval (الحالة القابلة للتغيير بس)
STATE_TABLES = [
    "refunds", "decisions", "approvals", "outbox", "escalations",
    "traces", "audit_log", "link_attempts", "conversation_turns", "sessions",
]


def is_pg() -> bool:
    return bool(config.DATABASE_URL)


def now() -> str:
    """الوقت الحالي UTC نص ISO (كل التواريخ في القاعدة UTC)."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ Postgres pool
_pool = None


def _get_pool():
    global _pool
    if _pool is None:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
        # prepare_threshold=None: إلزامي مع pgbouncer/Neon pooler (prepared statements بتتكسر).
        _pool = ConnectionPool(config.DATABASE_URL, min_size=0, max_size=6, open=True,
                               kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": None})
    return _pool


class Conn:
    def __init__(self, raw, pg: bool, readonly: bool = False):
        self.raw, self.pg, self.readonly, self._tx = raw, pg, readonly, False
        if pg and readonly:
            raw.execute("BEGIN READ ONLY")

    def _sql(self, sql: str) -> str:
        if self.pg:
            return sql.replace("?", "%s")
        return sql.replace(" FOR UPDATE", "")

    def execute(self, sql: str, params=()):
        if self.pg:
            return self.raw.execute(self._sql(sql), params)
        return self.raw.execute(self._sql(sql), params)

    def executemany(self, sql: str, rows):
        if self.pg:
            with self.raw.cursor() as cur:
                cur.executemany(self._sql(sql), rows)
            return None
        return self.raw.executemany(self._sql(sql), rows)

    def executescript(self, script: str):
        if self.pg:
            self.raw.execute(script)
        else:
            self.raw.executescript(script)

    def begin(self):
        self.raw.execute("BEGIN" if self.pg else "BEGIN IMMEDIATE")
        self._tx = True

    def commit(self):
        self.raw.execute("COMMIT")
        self._tx = False

    def rollback(self):
        if self._tx:
            self.raw.execute("ROLLBACK")
            self._tx = False

    def close(self):
        if self.pg:
            try:
                if self.readonly or self._tx:
                    self.raw.execute("ROLLBACK")
            finally:
                _get_pool().putconn(self.raw)
        else:
            self.raw.close()

    # اختصارات
    def one(self, sql, params=()):
        r = self.execute(sql, params).fetchone()
        return dict(r) if r is not None else None

    def all(self, sql, params=()):
        return [dict(r) for r in self.execute(sql, params).fetchall()]

    def scalar(self, sql, params=(), default=None):
        if not isinstance(params, (tuple, list)):   # تمرير الـ default كبارامتر تاني
            default, params = params, ()
        r = self.execute(sql, params).fetchone()
        if r is None:
            return default
        v = list(dict(r).values())[0] if isinstance(r, dict) or hasattr(r, "keys") else r[0]
        return default if v is None else v


def rw() -> Conn:
    if is_pg():
        return Conn(_get_pool().getconn(), True)
    Path(db_path()).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path(), timeout=15, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    return Conn(con, False)


def ro() -> Conn:
    """اتصال للقراءة فقط. أي كتابة بتفشل من الداتابيز نفسها، مش من الكود."""
    if is_pg():
        return Conn(_get_pool().getconn(), True, readonly=True)
    con = sqlite3.connect(f"file:{db_path()}?mode=ro", uri=True, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    return Conn(con, False, readonly=True)


# ------------------------------------------------------------------ schema
def _schema_sql() -> str:
    sql = SCHEMA.read_text(encoding="utf-8")
    if is_pg():
        sql = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        sql = sql.replace("DEFAULT CURRENT_TIMESTAMP",
                          "DEFAULT (to_char(now() at time zone 'utc','YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"'))")
    return sql


def init_db(reset: bool = False) -> None:
    if not is_pg():
        p = Path(db_path())
        if reset and p.exists():
            p.unlink()
    con = rw()
    try:
        if is_pg() and reset:
            if not config.ALLOW_DB_RESET:
                raise RuntimeError("reset على Postgres ممنوع من غير ALLOW_DB_RESET=1")
            con.execute("DROP TABLE IF EXISTS " + ",".join(TABLES) + " CASCADE")
        con.executescript(_schema_sql())
        if is_pg():
            _pg_vector_setup(con)
    finally:
        con.close()


def _pg_vector_setup(con: Conn) -> None:
    """pgvector لو متاح على السيرفر. لو مش متاح بنكمل بالـ JSON embeddings (نفس النتيجة، أبطأ شوية)."""
    try:
        con.execute("CREATE EXTENSION IF NOT EXISTS vector")
        con.execute(f"ALTER TABLE policy_chunks ADD COLUMN IF NOT EXISTS embedding_vec vector({config.EMBED_DIM})")
        con.execute("CREATE INDEX IF NOT EXISTS idx_chunks_vec ON policy_chunks USING hnsw (embedding_vec vector_cosine_ops)")
    except Exception:
        # مفيش extension أو مفيش صلاحية: نفضل شغالين، والـ rag.py بيكتشف ده بنفسه.
        pass


def has_pgvector() -> bool:
    if not is_pg():
        return False
    con = rw()
    try:
        r = con.execute("SELECT 1 FROM information_schema.columns "
                        "WHERE table_name='policy_chunks' AND column_name='embedding_vec'").fetchone()
        return r is not None
    finally:
        con.close()


_ready = False


def _columns(con: Conn, table: str) -> set:
    if con.pg:
        rows = con.all("SELECT column_name FROM information_schema.columns WHERE table_name=?", (table,))
        return {r["column_name"] for r in rows}
    return {r["name"] for r in con.execute(f"PRAGMA table_info({table})").fetchall()}


def schema_problems(con: Conn) -> list:
    """الأعمدة الناقصة من مخطط قديم. جدول مش موجود أصلاً = مش مشكلة (init_db هيعمله)."""
    out = []
    for table, cols in REQUIRED_COLUMNS.items():
        have = _columns(con, table)
        if not have:
            continue
        out += [f"{table}.{c}" for c in cols if c not in have]
    return out


def _old_schema_error(missing: list) -> SchemaTooOld:
    where = config.DATABASE_URL or db_path()
    return SchemaTooOld(
        f"database {where} has an old schema (missing: {', '.join(missing)}).\n"
        f"This is usually a v1.2 file left over from an earlier version; the current schema is v{SCHEMA_VERSION}.\n"
        "Fix: delete that file and run again, or run `python -m scripts.reset_db` "
        "(SQLite deletes and reseeds; Postgres needs ALLOW_DB_RESET=1).")


def ensure_ready() -> None:
    """بتتنادى مرة لكل process: تتحقق من المخطط، تنشئ الجداول، تزرع البيانات لو القاعدة فاضية، وتبني فهرس السياسات.
       ده آمن على serverless (كل instance بتعمل ده مرة واحدة)."""
    global _ready
    if _ready:
        return
    # الفحص قبل إنشاء الجداول: لو الملف قديم، الـ schema نفسه بيرمي "no such column"
    # جوه CREATE INDEX، وده بالظبط اللي بنمنعه.
    con = rw()
    try:
        missing = schema_problems(con)
    finally:
        con.close()
    if missing:
        # بنفشل بصوت عالي ورسالة مفهومة، مش بـ "no such column" وسط أول استعلام.
        raise _old_schema_error(missing)
    init_db()
    con = rw()
    try:
        empty = con.scalar("SELECT COUNT(*) FROM customers", default=0) == 0
    finally:
        con.close()
    if empty:
        seed()
    index_policies()
    _ready = True


def seed() -> None:
    from . import seedgen
    seedgen.seed_all()


def reset_state() -> None:
    """مسح الحالة المتغيرة بس (الطلبات/القرارات/الجلسات) — للاختبارات والـ eval. مبيمسحش بيانات العملاء."""
    if not config.ALLOW_DB_RESET:
        raise RuntimeError("reset_state محتاج ALLOW_DB_RESET=1")
    con = rw()
    try:
        for t in STATE_TABLES:
            con.execute(f"DELETE FROM {t}")
    finally:
        con.close()


# ------------------------------------------------------------------ السياسات (فهرس RAG)
def upsert_policy_chunks(chunks) -> None:
    from . import rag
    con = rw()
    try:
        for c in chunks:
            vec = rag.embed_document(c.title + " " + c.keywords + " " + c.text)
            con.execute(
                "INSERT INTO policy_chunks(id,doc,title,text,keywords,embedding,updated_at) VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT (id) DO UPDATE SET doc=excluded.doc,title=excluded.title,text=excluded.text,"
                "keywords=excluded.keywords,embedding=excluded.embedding,updated_at=excluded.updated_at",
                (c.id, c.doc, c.title, c.text, c.keywords, json.dumps(vec), now()))
            if is_pg() and has_pgvector():
                lit = "[" + ",".join(f"{x:.6f}" for x in vec) + "]"
                con.execute("UPDATE policy_chunks SET embedding_vec=?::vector WHERE id=?", (lit, c.id))
    finally:
        con.close()


def index_policies() -> int:
    """يبني فهرس السياسات من ملفات data/policies/*.md. بيرجع عدد الـ chunks."""
    from . import rag
    chunks = rag.load_chunks()
    upsert_policy_chunks(chunks)
    return len(chunks)


def policy_rows() -> list:
    con = rw()
    try:
        return con.all("SELECT id,doc,title,text,keywords,embedding FROM policy_chunks ORDER BY id")
    finally:
        con.close()


# ------------------------------------------------------------------ الجلسة والذاكرة
def set_session(user_id: str, customer_id: str):
    con = rw()
    try:
        con.execute(
            "INSERT INTO sessions(user_id,customer_id,linked_at) VALUES (?,?,?) "
            "ON CONFLICT (user_id) DO UPDATE SET customer_id=excluded.customer_id, linked_at=excluded.linked_at",
            (user_id, customer_id, now()))
    finally:
        con.close()


def get_session(user_id: str):
    con = rw()
    try:
        return con.one("SELECT customer_id,last_order_id,last_intents,tone FROM sessions WHERE user_id=?", (user_id,))
    finally:
        con.close()


def set_last_order(user_id: str, order_id: str):
    con = rw()
    try:
        con.execute("UPDATE sessions SET last_order_id=? WHERE user_id=?", (order_id, user_id))
    finally:
        con.close()


def set_last_intents(user_id: str, intents):
    con = rw()
    try:
        con.execute("UPDATE sessions SET last_intents=? WHERE user_id=?", (json.dumps(list(intents)), user_id))
    finally:
        con.close()


def set_tone(user_id: str, tone: str):
    con = rw()
    try:
        con.execute("UPDATE sessions SET tone=? WHERE user_id=?", (tone, user_id))
    finally:
        con.close()


def append_turn(user_id: str, conv_id, role: str, text: str, fallback: bool = False, keep: int = 40):
    con = rw()
    try:
        con.execute("INSERT INTO conversation_turns(user_id,conv_id,role,text,fallback,created_at) VALUES (?,?,?,?,?,?)",
                    (user_id, conv_id, role, text, 1 if fallback else 0, now()))
        con.execute("DELETE FROM conversation_turns WHERE user_id=? AND id NOT IN "
                    "(SELECT id FROM conversation_turns WHERE user_id=? ORDER BY id DESC LIMIT ?)",
                    (user_id, user_id, keep))
    finally:
        con.close()


def recent_turns(user_id: str, limit: int = 8):
    con = rw()
    try:
        rows = con.all("SELECT role,text,fallback,created_at FROM conversation_turns WHERE user_id=? "
                       "ORDER BY id DESC LIMIT ?", (user_id, limit))
    finally:
        con.close()
    return list(reversed(rows))


# ------------------------------------------------------------------ الربط (rate limit)
def record_link_attempt(user_id: str):
    con = rw()
    try:
        con.execute("INSERT INTO link_attempts(user_id,at) VALUES (?,?)", (user_id, now()))
    finally:
        con.close()


def link_attempts_since(user_id: str, minutes: int) -> int:
    cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes)) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")
    con = rw()
    try:
        return int(con.scalar("SELECT COUNT(*) FROM link_attempts WHERE user_id=? AND at>=?", (user_id, cutoff), 0))
    finally:
        con.close()


# ------------------------------------------------------------------ تدقيق
def audit(actor: str, action: str, target: str = "", meta=None):
    con = rw()
    try:
        con.execute("INSERT INTO audit_log(ts,actor,action,target,meta) VALUES (?,?,?,?,?)",
                    (now(), actor, action, target, json.dumps(meta or {}, ensure_ascii=False)))
    finally:
        con.close()
