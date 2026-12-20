-- مخطط قاعدة البيانات (SQLite محلياً، وبيتحوّل لـ Postgres في db.py: AUTOINCREMENT→SERIAL).
-- كل المبالغ INTEGER بالجنيه (مفيش float للفلوس). كل الأوقات UTC نص ISO.

CREATE TABLE IF NOT EXISTS categories (
  id TEXT PRIMARY KEY,
  name_ar TEXT NOT NULL,
  slug TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS products (
  id TEXT PRIMARY KEY,
  name_ar TEXT NOT NULL,
  category_id TEXT NOT NULL REFERENCES categories(id),
  price INTEGER NOT NULL,
  active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS customers (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  phone TEXT NOT NULL UNIQUE,          -- الرقم كامل: الربط بيستخدمه (مش آخر 4 أرقام بس)
  phone_secret4 TEXT NOT NULL,         -- سر تجريبي (بديل الـ OTP): آخر 4 أرقام من رقم قومي وهمي
  governorate TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone);

CREATE TABLE IF NOT EXISTS addresses (
  id TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL REFERENCES customers(id),
  governorate TEXT NOT NULL,
  city TEXT NOT NULL,
  street TEXT NOT NULL,
  building TEXT,
  phone TEXT,
  is_default INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_addresses_customer ON addresses(customer_id);

CREATE TABLE IF NOT EXISTS orders (
  id TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL REFERENCES customers(id),
  address_id TEXT,
  status TEXT NOT NULL CHECK (status IN ('processing','shipped','delivered','delayed','cancelled')),
  placed_at TEXT NOT NULL,
  event_date TEXT,                     -- تاريخ التسليم/الميعاد المتوقع (ISO date)
  total INTEGER NOT NULL,              -- بالجنيه، integer
  payment_method TEXT NOT NULL DEFAULT 'cod',
  notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id, placed_at);

CREATE TABLE IF NOT EXISTS order_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id TEXT NOT NULL REFERENCES orders(id),
  product_id TEXT NOT NULL REFERENCES products(id),
  qty INTEGER NOT NULL,
  unit_price INTEGER NOT NULL,
  line_total INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);

CREATE TABLE IF NOT EXISTS shipments (
  id TEXT PRIMARY KEY,
  order_id TEXT NOT NULL REFERENCES orders(id),
  carrier TEXT NOT NULL,
  tracking_no TEXT NOT NULL,
  status TEXT NOT NULL,
  shipped_at TEXT,
  delivered_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_shipments_order ON shipments(order_id);

CREATE TABLE IF NOT EXISTS shipment_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  shipment_id TEXT NOT NULL REFERENCES shipments(id),
  ts TEXT NOT NULL,
  status TEXT NOT NULL,
  location TEXT,
  note TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_shipment ON shipment_events(shipment_id, ts);

CREATE TABLE IF NOT EXISTS policy_chunks (
  id TEXT PRIMARY KEY,
  doc TEXT NOT NULL,
  title TEXT NOT NULL,
  text TEXT NOT NULL,
  keywords TEXT NOT NULL DEFAULT '',
  embedding TEXT,                      -- JSON list[float] (كل قواعد البيانات)
  updated_at TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
  user_id TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL,
  linked_at TEXT DEFAULT CURRENT_TIMESTAMP,
  last_order_id TEXT,
  last_intents TEXT,
  tone TEXT
);

CREATE TABLE IF NOT EXISTS conversation_turns (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  conv_id TEXT,
  role TEXT NOT NULL CHECK (role IN ('user','assistant')),
  text TEXT NOT NULL,
  fallback INTEGER NOT NULL DEFAULT 0,  -- الرد جه من القالب الحتمي مش من موديل
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_turns_user ON conversation_turns(user_id, id);

CREATE TABLE IF NOT EXISTS approvals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conv_id TEXT, user_id TEXT, customer_id TEXT, order_id TEXT,
  kind TEXT NOT NULL CHECK (kind IN ('refund','discount')),
  amount INTEGER,                       -- NULL للخصم لحد ما المشرف يحدده
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','approved','rejected','executed')),
  proposal TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  decided_by TEXT, decided_at TEXT, reason TEXT,
  risk TEXT,
  nudged INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status, created_at);

CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  approval_id INTEGER NOT NULL REFERENCES approvals(id),
  decision TEXT NOT NULL,
  reviewer TEXT NOT NULL,
  reason TEXT,
  proposal_snapshot TEXT,
  amount INTEGER,
  decided_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS refunds (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  approval_id INTEGER NOT NULL,
  order_id TEXT NOT NULL,
  amount INTEGER NOT NULL,
  idempotency_key TEXT NOT NULL UNIQUE,   -- ده اللي بيمنع الاسترجاع مرتين
  executed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  text TEXT NOT NULL,
  kind TEXT DEFAULT 'decision',
  sent INTEGER DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_outbox_user ON outbox(user_id, sent);

CREATE TABLE IF NOT EXISTS escalations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conv_id TEXT, user_id TEXT, reason TEXT, summary TEXT,
  status TEXT DEFAULT 'open',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS traces (
  conv_id TEXT PRIMARY KEY,
  user_id TEXT,
  created_at TEXT NOT NULL,
  data TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  target TEXT,
  meta TEXT
);

CREATE TABLE IF NOT EXISTS link_attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS historical_cases (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id TEXT NOT NULL,
  customer_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  amount INTEGER,
  decision TEXT NOT NULL,
  reviewer TEXT NOT NULL,
  reason TEXT,
  decided_at TEXT NOT NULL
);
