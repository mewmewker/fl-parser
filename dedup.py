import hashlib
import re

BITS = 64
MASK = (1 << BITS) - 1


def simhash(text):
    tokens = re.findall(r"\w+", (text or "").casefold())
    if not tokens:
        return 0
    v = [0] * BITS
    for token in tokens:
        h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
        for i in range(BITS):
            bit = (h >> i) & 1
            v[i] += 1 if bit else -1
    fingerprint = 0
    for i in range(BITS):
        if v[i] > 0:
            fingerprint |= (1 << i)
    return fingerprint if fingerprint < 1 << (BITS - 1) else fingerprint - (1 << BITS)

def hamming(a, b):
    return ((a ^ b) & MASK).bit_count()

def find_duplicate(db, order_data, hours=48, threshold=7):
    """Ищет дубликат среди заказов с других бирж за последние N часов."""
    from datetime import datetime, timedelta, timezone
    from models import Order
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    new_hash = order_data["simhash"]
    title = order_data["title"].casefold()
    description = order_data.get("description") or ""
    candidates = db.query(Order).filter(
        Order.created_at >= cutoff,
        Order.source != order_data["source"],
        Order.source != "fiverr",
        Order.is_duplicate.is_(False),
    ).order_by(Order.created_at.desc(), Order.id.desc()).limit(500)
    for old in candidates:
        if (len(description) >= 60 and len(old.description or "") >= 60
                and (old.title or "").casefold() == title
                and old.simhash and hamming(new_hash, old.simhash) <= threshold):
            return old.id
    return None
