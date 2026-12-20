"""مولّد البيانات الواقعية. حتمي بالكامل: نفس SEED = نفس البيانات بالحرف.

بيولّد: 12 تصنيف، 150 منتج، 300 عميل (+5 عملاء تثبيت للاختبارات)، 300 عنوان،
1200 أوردر (+15 أوردر تثبيت)، ~3000 بند أوردر، شحنات وأحداث شحن، و60 حالة استرجاع تاريخية.
كل المبالغ INTEGER بالجنيه. كل الأوقات نص ISO (UTC).
"""
import datetime
import random

from . import config, db

SEED_TODAY = datetime.date.fromisoformat(config.SEED_TODAY)

MALE = ["أحمد", "محمد", "محمود", "مصطفى", "عمر", "كريم", "يوسف", "إبراهيم", "خالد", "طارق",
        "حسام", "عمرو", "سامح", "شريف", "وليد", "أشرف", "هاني", "عماد", "تامر", "أسامة",
        "زياد", "مروان", "بلال", "سيد", "فتحي", "جمال", "رامي", "عصام", "ياسر", "عبدالله",
        "عبدالرحمن", "صلاح", "مجدي", "نبيل", "أيمن", "سعيد", "حسن", "علاء", "مؤمن", "إسلام"]
FEMALE = ["منى", "سارة", "فاطمة", "عائشة", "هبة", "دينا", "نور", "مي", "رانيا", "شيماء",
          "إيمان", "نهى", "ياسمين", "أمل", "سلمى", "مريم", "هند", "سهام", "ولاء", "بسمة",
          "ريم", "إسراء", "آلاء", "شروق", "نيرة", "هالة", "عبير", "لمياء", "صفاء", "أمنية",
          "رحمة", "حنان", "سوزان", "ماجدة", "غادة", "نادية"]
FAMILY = ["شعبان", "عبدالحميد", "السيد", "حسنين", "محمود", "فتحي", "الجندي", "الشافعي", "عبدالرحمن",
          "بدوي", "رزق", "غانم", "سليمان", "منصور", "عوض", "حمدي", "زكي", "صابر", "عبدالعزيز",
          "الشريف", "الديب", "الطاهر", "سعد", "قنديل", "مرسي", "نصار", "هلال", "يونس", "سليم",
          "عطية", "فؤاد", "كامل", "لطفي", "مبارك", "نجيب", "الحلواني"]

GOVERNORATES = [
    ("القاهرة", ["مدينة نصر", "المعادي", "حلوان", "مصر الجديدة", "شبرا"]),
    ("الجيزة", ["الدقي", "المهندسين", "6 أكتوبر", "الهرم"]),
    ("الإسكندرية", ["سموحة", "العجمي", "سيدي جابر", "المنتزه"]),
    ("أسيوط", ["الوليدية", "ديروط", "أبنوب"]),
    ("المنيا", ["ملوي", "سمالوط"]),
    ("سوهاج", ["طهطا", "جرجا"]),
    ("الدقهلية", ["المنصورة", "طلخا"]),
    ("الشرقية", ["الزقازيق", "بلبيس"]),
    ("الغربية", ["طنطا", "المحلة"]),
    ("القليوبية", ["بنها", "شبرا الخيمة"]),
    ("المنوفية", ["شبين الكوم", "منوف"]),
    ("البحيرة", ["دمنهور", "كفر الدوار"]),
    ("الفيوم", ["الفيوم", "سنورس"]),
    ("بني سويف", ["بني سويف", "الواسطى"]),
    ("أسوان", ["أسوان", "كوم أمبو"]),
    ("الأقصر", ["الأقصر", "إسنا"]),
    ("بورسعيد", ["الشرق", "المناخ"]),
    ("السويس", ["الأربعين", "عتاقة"]),
    ("الإسماعيلية", ["الإسماعيلية", "فايد"]),
    ("دمياط", ["دمياط", "رأس البر"]),
    ("كفر الشيخ", ["كفر الشيخ", "دسوق"]),
    ("مطروح", ["مرسى مطروح", "الحمام"]),
]

CATEGORIES = [
    ("CAT01", "موبايلات وأكسسوارات", "mobiles"),
    ("CAT02", "لابتوبات", "laptops"),
    ("CAT03", "سماعات", "audio"),
    ("CAT04", "ساعات ذكية", "wearables"),
    ("CAT05", "شاشات", "monitors"),
    ("CAT06", "أجهزة منزلية صغيرة", "home"),
    ("CAT07", "شواحن وكابلات", "cables"),
    ("CAT08", "كاميرات", "cameras"),
    ("CAT09", "طابعات ومستلزمات", "printers"),
    ("CAT10", "ألعاب وترفيه", "gaming"),
    ("CAT11", "تخزين وفلاشات", "storage"),
    ("CAT12", "راوترات وشبكات", "network"),
]

# (اسم أساسي، تصنيف، مدى السعر)
PRODUCT_BASES = {
    "CAT01": [("موبايل", 4500, 24000), ("جراب موبايل", 60, 400), ("سكرين حماية", 40, 250), ("حامل موبايل", 80, 350)],
    "CAT02": [("لابتوب", 14000, 45000), ("شنطة لابتوب", 250, 1200), ("ستاند لابتوب", 180, 900)],
    "CAT03": [("سماعة بلوتوث", 450, 3500), ("سماعة رأس", 700, 6000), ("سماعة سلكية", 120, 800)],
    "CAT04": [("ساعة ذكية", 900, 6500), ("سوار رياضي", 300, 1800)],
    "CAT05": [("شاشة", 3200, 18000), ("شاشة محمولة", 4500, 12000)],
    "CAT06": [("خلاط", 900, 3500), ("مكواة بخار", 600, 2400), ("مكنسة كهربائية", 1800, 9000), ("كيتشن ماشين", 2500, 12000)],
    "CAT07": [("شاحن سريع", 180, 1200), ("كابل شحن", 60, 350), ("باور بانك", 350, 2200), ("شاحن لاسلكي", 300, 1500)],
    "CAT08": [("كاميرا ويب", 500, 3200), ("كاميرا تصوير", 6000, 30000)],
    "CAT09": [("طابعة", 2200, 9000), ("خرطوشة حبر", 250, 1400)],
    "CAT10": [("يد تحكم", 700, 3200), ("ماوس جيمنج", 300, 2400), ("كيبورد ميكانيكي", 900, 4500)],
    "CAT11": [("فلاشة", 120, 900), ("هارد خارجي", 900, 5200), ("كارت ميموري", 150, 1400)],
    "CAT12": [("راوتر", 700, 4500), ("مقوي شبكة", 250, 1500)],
}
BRANDS = ["سامسونج", "أبل", "شاومي", "لينوفو", "إتش بي", "ديل", "سوني", "جيه بي إل", "أنكر", "باسيفيك",
          "تورنيدو", "فريش", "كانون", "إبسون", "لوجيتك", "تي بي لينك", "كينجستون", "سان ديسك", "ريلمي", "أوبو"]

CARRIERS = ["أرامكس", "بوسطة", "دي إتش إل", "مرسول", "نايل إكسبريس"]
REVIEWERS = ["سلمى.م", "أحمد.ع", "نهى.ح", "كريم.ش"]

# عملاء وأوردرات التثبيت: نفس بيانات v1.2 بالحرف، عشان الاختبارات القديمة تفضل شغالة.
FIXTURE_CUSTOMERS = [
    ("C1", "أحمد", "01012345678", "4412"),
    ("C2", "منى", "01123456789", "9081"),
    ("C3", "كريم", "01234567890", "3377"),
    ("C4", "سارة", "01512340001", "7702"),
    ("C5", "عمر", "01098761234", "1265"),
]
FIXTURE_ORDERS = [
    ("ORD-1001", "C1", "delivered", "2026-11-28", 450, "سماعة بلوتوث"),
    ("ORD-1002", "C1", "shipped", "2026-12-10", 1250, "شنطة لاب توب"),
    ("ORD-1003", "C1", "processing", "2026-12-14", 320, "كفر موبايل"),
    ("ORD-1004", "C2", "delivered", "2026-12-01", 780, "ساعة ذكية"),
    ("ORD-1005", "C2", "cancelled", None, 210, "شاحن سريع"),
    ("ORD-1006", "C2", "shipped", "2026-12-11", 1999, "كيبورد ميكانيكي"),
    ("ORD-1007", "C3", "delayed", "2026-12-15", 560, "ماوس لاسلكي"),
    ("ORD-1008", "C3", "delivered", "2026-11-20", 90, "كابل شحن"),
    ("ORD-1009", "C3", "processing", "2026-12-13", 2400, "سماعات رأس"),
    ("ORD-1010", "C4", "shipped", "2026-12-09", 135, "حامل موبايل"),
    ("ORD-1011", "C4", "delivered", "2026-12-03", 870, "باور بانك"),
    ("ORD-1012", "C4", "cancelled", None, 640, "ستاند لاب توب"),
    ("ORD-1013", "C5", "delayed", "2026-12-16", 1100, "كاميرا ويب"),
    ("ORD-1014", "C5", "processing", "2026-12-12", 75, "جراب سماعة"),
    ("ORD-1015", "C5", "delivered", "2026-11-30", 3200, "شاشة 24 بوصة"),
]


def _iso(d: datetime.date, hh: int = 12, mm: int = 0) -> str:
    return f"{d.isoformat()}T{hh:02d}:{mm:02d}:00Z"


def _phone(rng, i: int) -> str:
    prefix = ["010", "011", "012", "015"][i % 4]
    return prefix + f"{i:08d}"


def build() -> dict:
    """يبني كل الصفوف في الذاكرة (من غير كتابة) — عشان الاختبارات تقدر تتحقق من الأحجام."""
    rng = random.Random(config.SEED)
    scale = 1 if config.SEED_SCALE == "full" else 0.15
    n_customers = max(20, int(300 * scale))
    n_orders = max(60, int(1200 * scale))

    cats = [{"id": cid, "name_ar": name, "slug": slug} for cid, name, slug in CATEGORIES]

    # ---- منتجات
    products = []
    idx = 0
    while len(products) < 150:
        cid, name, _ = CATEGORIES[idx % len(CATEGORIES)]
        bases = PRODUCT_BASES[cid]
        base, lo, hi = bases[(idx // len(CATEGORIES)) % len(bases)]
        brand = BRANDS[(idx * 7 + 3) % len(BRANDS)]
        model = f"{(idx * 37) % 900 + 100}"
        price = int(round((lo + (hi - lo) * (((idx * 53) % 100) / 100)) / 5) * 5)
        products.append({"id": f"P{len(products) + 1:03d}", "name_ar": f"{base} {brand} {model}",
                         "category_id": cid, "price": max(lo, price), "active": 1})
        idx += 1

    # ---- عملاء
    customers, addresses = [], []
    for i, (cid, name, phone, sec) in enumerate(FIXTURE_CUSTOMERS):
        gov, cities = GOVERNORATES[i % len(GOVERNORATES)]
        customers.append({"id": cid, "name": name, "phone": phone, "phone_secret4": sec,
                          "governorate": gov, "created_at": _iso(SEED_TODAY - datetime.timedelta(days=400 + i))})
        addresses.append({"id": f"AD{cid}", "customer_id": cid, "governorate": gov, "city": cities[0],
                          "street": f"{rng.choice(['شارع الجمهورية', 'شارع النيل', 'شارع الهرم', 'شارع الجيش'])}",
                          "building": str(rng.randint(1, 90)), "phone": phone, "is_default": 1})
    for i in range(n_customers):
        gender_pool = MALE if i % 2 == 0 else FEMALE
        name = f"{rng.choice(gender_pool)} {rng.choice(FAMILY)}"
        gov, cities = GOVERNORATES[i % len(GOVERNORATES)]
        city = cities[i % len(cities)]
        cid = f"C{i + 1:03d}"
        phone = _phone(rng, i + 7)
        customers.append({"id": cid, "name": name, "phone": phone,
                          "phone_secret4": f"{(i * 3719 + 104729) % 10000:04d}", "governorate": gov,
                          "created_at": _iso(SEED_TODAY - datetime.timedelta(days=rng.randint(5, 500)))})
        addresses.append({"id": f"AD{i + 1:03d}", "customer_id": cid, "governorate": gov, "city": city,
                          "street": rng.choice(["شارع الجمهورية", "شارع النيل", "شارع الهرم", "شارع الجيش",
                                                "شارع 26 يوليو", "شارع سعد زغلول", "شارع التحرير"]),
                          "building": str(rng.randint(1, 120)), "phone": phone, "is_default": 1})

    addr_of = {a["customer_id"]: a["id"] for a in addresses}

    # ---- أوردرات التثبيت
    orders, items = [], []
    for oid, cid, status, edate, total, item_name in FIXTURE_ORDERS:
        placed = datetime.date.fromisoformat(edate) - datetime.timedelta(days=4) if edate else SEED_TODAY - datetime.timedelta(days=20)
        orders.append({"id": oid, "customer_id": cid, "address_id": addr_of[cid], "status": status,
                       "placed_at": _iso(placed, 10, 0), "event_date": edate, "total": total,
                       "payment_method": "cod", "notes": item_name})
        items.append({"order_id": oid, "product_id": products[(int(oid.split("-")[1]) * 3) % 150]["id"],
                      "qty": 1, "unit_price": total, "line_total": total})

    # ---- أوردرات بالجملة
    status_pool = (["delivered"] * 45 + ["shipped"] * 20 + ["processing"] * 15 + ["delayed"] * 8 + ["cancelled"] * 7 + ["delivered"] * 5)
    for i in range(n_orders):
        cid = customers[rng.randrange(5, len(customers))]["id"]
        oid = f"ORD-{200001 + i}"
        status = status_pool[(i * 17 + rng.randint(0, 6)) % len(status_pool)]
        placed = SEED_TODAY - datetime.timedelta(days=rng.randint(1, 150))
        if status == "delivered":
            event = placed + datetime.timedelta(days=rng.randint(2, 8))
        elif status == "shipped":
            event = placed + datetime.timedelta(days=rng.randint(2, 6))
        elif status == "processing":
            event = placed + datetime.timedelta(days=rng.randint(3, 7))
        elif status == "delayed":
            event = placed + datetime.timedelta(days=rng.randint(8, 14))
        else:
            event = None
        n_items = rng.choice([1, 2, 2, 3, 3, 4])
        total = 0
        order_items = []
        for _ in range(n_items):
            p = products[rng.randrange(len(products))]
            qty = rng.choice([1, 1, 1, 2, 2, 3])
            line = p["price"] * qty
            total += line
            order_items.append({"order_id": oid, "product_id": p["id"], "qty": qty,
                                "unit_price": p["price"], "line_total": line})
        items.extend(order_items)
        orders.append({"id": oid, "customer_id": cid, "address_id": addr_of[cid], "status": status,
                       "placed_at": _iso(placed, rng.randint(8, 21), rng.choice([0, 15, 30, 45])),
                       "event_date": event.isoformat() if event else None, "total": total,
                       "payment_method": rng.choice(["cod", "card", "wallet"]), "notes": None})

    # ---- شحنات وأحداثها
    shipments, events = [], []
    ship_i = 0
    for o in orders:
        if o["status"] == "cancelled" or o["status"] == "processing":
            continue
        ship_i += 1
        sid = f"SHP{ship_i:05d}"
        placed = datetime.date.fromisoformat(o["placed_at"][:10])
        shipped_at = placed + datetime.timedelta(days=rng.randint(1, 2))
        delivered = o["status"] == "delivered"
        shipments.append({"id": sid, "order_id": o["id"], "carrier": rng.choice(CARRIERS),
                          "tracking_no": f"TRK{ship_i:07d}",
                          "status": "delivered" if delivered else ("delayed" if o["status"] == "delayed" else "in_transit"),
                          "shipped_at": _iso(shipped_at, 9, 30),
                          "delivered_at": _iso(datetime.date.fromisoformat(o["event_date"]), 17, 0) if delivered and o["event_date"] else None})
        events.append({"shipment_id": sid, "ts": _iso(shipped_at, 9, 30), "status": "picked_up",
                       "location": "مخزن القاهرة", "note": "اتسلم للشحن"})
        events.append({"shipment_id": sid, "ts": _iso(shipped_at + datetime.timedelta(days=1), 6, 0),
                       "status": "in_transit", "location": "مركز الفرز", "note": "في الطريق"})
        if delivered and o["event_date"]:
            events.append({"shipment_id": sid, "ts": _iso(datetime.date.fromisoformat(o["event_date"]), 17, 0),
                           "status": "delivered", "location": "عنوان العميل", "note": "اتسلم"})
        if o["status"] == "delayed":
            events.append({"shipment_id": sid, "ts": _iso(placed + datetime.timedelta(days=7), 12, 0),
                           "status": "delayed", "location": "مركز الفرز", "note": "تأخير في الشحن"})

    # ---- حالات تاريخية (60)
    hist = []
    eligible = [o for o in orders if o["status"] in ("delivered", "delayed")]
    for i in range(60):
        o = eligible[(i * 13 + 5) % len(eligible)]
        decision = "approve" if i % 3 != 2 else "reject"
        hist.append({"order_id": o["id"], "customer_id": o["customer_id"],
                     "kind": "discount" if i % 5 == 0 else "refund",
                     "amount": (o["total"] // 2) if i % 5 == 0 else o["total"],
                     "decision": decision, "reviewer": REVIEWERS[i % len(REVIEWERS)],
                     "reason": "منتج تالف" if decision == "approve" else "بره مدة الإرجاع",
                     "decided_at": _iso(SEED_TODAY - datetime.timedelta(days=10 + i))})

    return {"categories": cats, "products": products, "customers": customers, "addresses": addresses,
            "orders": orders, "items": items, "shipments": shipments, "events": events, "historical": hist}


def seed_all() -> dict:
    """يكتب البيانات في القاعدة داخل معاملة واحدة. بيرجع الأحجام الفعلية."""
    data = build()
    db.init_db(reset=False)
    con = db.rw()
    try:
        con.begin()
        con.executemany("INSERT INTO categories(id,name_ar,slug) VALUES (?,?,?) ON CONFLICT (id) DO NOTHING",
                        [(c["id"], c["name_ar"], c["slug"]) for c in data["categories"]])
        con.executemany("INSERT INTO products(id,name_ar,category_id,price,active) VALUES (?,?,?,?,?) "
                        "ON CONFLICT (id) DO NOTHING",
                        [(p["id"], p["name_ar"], p["category_id"], p["price"], p["active"]) for p in data["products"]])
        con.executemany("INSERT INTO customers(id,name,phone,phone_secret4,governorate,created_at) VALUES (?,?,?,?,?,?) "
                        "ON CONFLICT (id) DO NOTHING",
                        [(c["id"], c["name"], c["phone"], c["phone_secret4"], c["governorate"], c["created_at"])
                         for c in data["customers"]])
        con.executemany("INSERT INTO addresses(id,customer_id,governorate,city,street,building,phone,is_default) "
                        "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING",
                        [(a["id"], a["customer_id"], a["governorate"], a["city"], a["street"], a["building"],
                          a["phone"], a["is_default"]) for a in data["addresses"]])
        con.executemany("INSERT INTO orders(id,customer_id,address_id,status,placed_at,event_date,total,payment_method,notes) "
                        "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING",
                        [(o["id"], o["customer_id"], o["address_id"], o["status"], o["placed_at"], o["event_date"],
                          o["total"], o["payment_method"], o["notes"]) for o in data["orders"]])
        con.executemany("INSERT INTO order_items(order_id,product_id,qty,unit_price,line_total) VALUES (?,?,?,?,?)",
                        [(i["order_id"], i["product_id"], i["qty"], i["unit_price"], i["line_total"]) for i in data["items"]])
        con.executemany("INSERT INTO shipments(id,order_id,carrier,tracking_no,status,shipped_at,delivered_at) "
                        "VALUES (?,?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING",
                        [(s["id"], s["order_id"], s["carrier"], s["tracking_no"], s["status"], s["shipped_at"],
                          s["delivered_at"]) for s in data["shipments"]])
        con.executemany("INSERT INTO shipment_events(shipment_id,ts,status,location,note) VALUES (?,?,?,?,?)",
                        [(e["shipment_id"], e["ts"], e["status"], e["location"], e["note"]) for e in data["events"]])
        con.executemany("INSERT INTO historical_cases(order_id,customer_id,kind,amount,decision,reviewer,reason,decided_at) "
                        "VALUES (?,?,?,?,?,?,?,?)",
                        [(h["order_id"], h["customer_id"], h["kind"], h["amount"], h["decision"], h["reviewer"],
                          h["reason"], h["decided_at"]) for h in data["historical"]])
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    return {"customers": len(data["customers"]), "orders": len(data["orders"]), "order_items": len(data["items"]),
            "products": len(data["products"]), "categories": len(data["categories"]),
            "shipments": len(data["shipments"]), "shipment_events": len(data["events"]),
            "historical_cases": len(data["historical"]), "addresses": len(data["addresses"])}


if __name__ == "__main__":
    print(seed_all())
