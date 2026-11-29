"""SQLite data layer for AgriVision: accounts, equipment rental, community, profiles.

The `farmers` table and its password hashing (PBKDF2-SHA256, 600,000 iterations,
16-byte salt) are unchanged, so accounts created by earlier versions still work.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from PIL import Image, ImageOps, UnidentifiedImageError

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "farmers.sqlite3"
PASSWORD_ITERATIONS = 600_000
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

MAX_IMAGE_SIDE = 1280
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}

EQUIPMENT_CATEGORIES = [
    "Tractor", "Harvester", "Sprayer", "Rotavator / Tiller", "Seed drill / Planter",
    "Thresher", "Water pump", "Drone sprayer", "Trolley / Transport", "Other",
]
ROLES = ["Farmer", "Agriculture expert"]
BOOKING_STATUSES = ("Pending", "Confirmed", "Declined", "Cancelled")
HOURLY_CAPACITY_PER_DAY = 10  # working hours an hourly machine can be booked per day


# --------------------------------------------------------------------------- #
# Connection helpers
# --------------------------------------------------------------------------- #
def set_db_path(path: Path | str) -> None:
    """Point the module at another database file (used by the tests)."""
    global DB_PATH
    DB_PATH = Path(path)


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS farmers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_salt BLOB NOT NULL,
    password_hash BLOB NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS farmer_profiles (
    farmer_id INTEGER PRIMARY KEY REFERENCES farmers(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'Farmer',
    district TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS equipment (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER REFERENCES farmers(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL,
    price REAL NOT NULL,
    price_unit TEXT NOT NULL DEFAULT 'day' CHECK (price_unit IN ('hour', 'day')),
    contact_phone TEXT NOT NULL DEFAULT '',
    image BLOB,
    available INTEGER NOT NULL DEFAULT 1,
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS equipment_bookings (
    id INTEGER PRIMARY KEY,
    equipment_id INTEGER NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    renter_id INTEGER NOT NULL REFERENCES farmers(id) ON DELETE CASCADE,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    quantity REAL NOT NULL,
    total_cost REAL NOT NULL,
    renter_phone TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Pending',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS community_posts (
    id INTEGER PRIMARY KEY,
    author_id INTEGER NOT NULL REFERENCES farmers(id) ON DELETE CASCADE,
    crop TEXT NOT NULL DEFAULT 'General',
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    solved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS post_images (
    id INTEGER PRIMARY KEY,
    post_id INTEGER NOT NULL REFERENCES community_posts(id) ON DELETE CASCADE,
    data BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS post_replies (
    id INTEGER PRIMARY KEY,
    post_id INTEGER NOT NULL REFERENCES community_posts(id) ON DELETE CASCADE,
    author_id INTEGER REFERENCES farmers(id) ON DELETE CASCADE,
    is_ai INTEGER NOT NULL DEFAULT 0,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS reply_votes (
    reply_id INTEGER NOT NULL REFERENCES post_replies(id) ON DELETE CASCADE,
    farmer_id INTEGER NOT NULL REFERENCES farmers(id) ON DELETE CASCADE,
    PRIMARY KEY (reply_id, farmer_id)
);
CREATE INDEX IF NOT EXISTS idx_bookings_equipment ON equipment_bookings(equipment_id);
CREATE INDEX IF NOT EXISTS idx_bookings_renter ON equipment_bookings(renter_id);
CREATE INDEX IF NOT EXISTS idx_posts_created ON community_posts(created_at);
CREATE INDEX IF NOT EXISTS idx_replies_post ON post_replies(post_id);
"""

SAMPLE_EQUIPMENT = [
    ("Mahindra 575 DI tractor (45 HP)", "Tractor", "Sample listing. Good for ploughing, cultivator and trolley work.", "Warangal", 700, "hour"),
    ("Combine harvester (paddy / wheat)", "Harvester", "Sample listing. Operator included. Price per hour of harvesting.", "Karimnagar", 2200, "hour"),
    ("Battery knapsack sprayer (16 L)", "Sprayer", "Sample listing. Ideal for cotton, chilli and vegetables.", "Hanamkonda", 150, "day"),
    ("Rotavator (6 ft)", "Rotavator / Tiller", "Sample listing. Needs a 45 HP+ tractor.", "Khammam", 600, "hour"),
    ("Drone sprayer with pilot", "Drone sprayer", "Sample listing. Per hour of spraying; pilot included.", "Nalgonda", 900, "hour"),
    ("Paddy thresher", "Thresher", "Sample listing. Tractor-driven; transport extra.", "Siddipet", 1200, "day"),
]


def init_db(seed_samples: bool = True) -> None:
    with db() as conn:
        conn.executescript(SCHEMA)
        if seed_samples:
            has_any = conn.execute("SELECT COUNT(*) FROM equipment").fetchone()[0]
            if not has_any:
                conn.executemany(
                    "INSERT INTO equipment (owner_id, name, category, description, location, price, price_unit, is_sample)"
                    " VALUES (NULL, ?, ?, ?, ?, ?, ?, 1)",
                    SAMPLE_EQUIPMENT,
                )


# --------------------------------------------------------------------------- #
# Accounts
# --------------------------------------------------------------------------- #
def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)


def create_farmer_account(name: str, email: str, password: str) -> bool:
    """Returns False if the e-mail is already registered."""
    salt = secrets.token_bytes(16)
    try:
        with db() as conn:
            cur = conn.execute(
                "INSERT INTO farmers (name, email, password_salt, password_hash) VALUES (?, ?, ?, ?)",
                (name, email, salt, _hash(password, salt)),
            )
            conn.execute("INSERT OR IGNORE INTO farmer_profiles (farmer_id) VALUES (?)", (cur.lastrowid,))
        return True
    except sqlite3.IntegrityError:
        return False


def authenticate_farmer(email: str, password: str) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute(
            "SELECT id, name, email, password_salt, password_hash FROM farmers WHERE email = ?", (email,)
        ).fetchone()
        if row is None:
            return None
        if not hmac.compare_digest(_hash(password, row["password_salt"]), row["password_hash"]):
            return None
        conn.execute("INSERT OR IGNORE INTO farmer_profiles (farmer_id) VALUES (?)", (row["id"],))
    return {"id": row["id"], "name": row["name"], "email": row["email"]}


def get_profile(farmer_id: int) -> dict[str, Any]:
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO farmer_profiles (farmer_id) VALUES (?)", (farmer_id,))
        row = conn.execute(
            "SELECT f.id, f.name, f.email, p.role, p.district, p.phone FROM farmers f "
            "JOIN farmer_profiles p ON p.farmer_id = f.id WHERE f.id = ?",
            (farmer_id,),
        ).fetchone()
    return dict(row)


def update_profile(farmer_id: int, role: str, district: str, phone: str) -> None:
    role = role if role in ROLES else "Farmer"
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO farmer_profiles (farmer_id) VALUES (?)", (farmer_id,))
        conn.execute(
            "UPDATE farmer_profiles SET role = ?, district = ?, phone = ? WHERE farmer_id = ?",
            (role, district.strip()[:80], clean_phone(phone), farmer_id),
        )


def clean_phone(phone: str) -> str:
    digits = re.sub(r"[^\d+]", "", phone or "")
    return digits[:15]


def valid_phone(phone: str) -> bool:
    digits = re.sub(r"\D", "", phone or "")
    return 10 <= len(digits) <= 13


# --------------------------------------------------------------------------- #
# Images
# --------------------------------------------------------------------------- #
def prepare_image(data: bytes) -> bytes:
    """Validate an upload and return a compressed JPEG (max 1280 px) for storage."""
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            probe.verify()
        if fmt not in ALLOWED_IMAGE_FORMATS:
            raise ValueError("Upload a JPEG, PNG or WebP image.")
        with Image.open(io.BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
            out = io.BytesIO()
            image.save(out, format="JPEG", quality=85, optimize=True)
            return out.getvalue()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Upload a valid JPEG, PNG or WebP image.") from exc


# --------------------------------------------------------------------------- #
# Equipment rental
# --------------------------------------------------------------------------- #
def add_equipment(owner_id: int, name: str, category: str, description: str, location: str,
                  price: float, price_unit: str, phone: str, image: bytes | None) -> int:
    name, location = name.strip(), location.strip()
    if not name or not location:
        raise ValueError("Enter the equipment name and its location.")
    if category not in EQUIPMENT_CATEGORIES:
        raise ValueError("Choose a valid equipment type.")
    if price_unit not in ("hour", "day"):
        raise ValueError("Price must be per hour or per day.")
    if not price or price <= 0:
        raise ValueError("Enter a rental price greater than zero.")
    if not valid_phone(phone):
        raise ValueError("Enter a valid contact phone number (10 digits).")
    stored = prepare_image(image) if image else None
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO equipment (owner_id, name, category, description, location, price, price_unit, contact_phone, image)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (owner_id, name[:120], category, description.strip()[:1000], location[:120],
             float(price), price_unit, clean_phone(phone), stored),
        )
        return int(cur.lastrowid)


def search_equipment(category: str | None = None, location: str = "", max_price: float | None = None,
                     text: str = "", only_available: bool = True) -> list[dict[str, Any]]:
    sql = ("SELECT e.id, e.owner_id, e.name, e.category, e.description, e.location, e.price, e.price_unit, "
           "e.contact_phone, e.image, e.available, e.is_sample, e.created_at, f.name AS owner_name "
           "FROM equipment e LEFT JOIN farmers f ON f.id = e.owner_id WHERE 1=1")
    args: list[Any] = []
    if only_available:
        sql += " AND e.available = 1"
    if category and category != "All":
        sql += " AND e.category = ?"
        args.append(category)
    if location.strip():
        sql += " AND e.location LIKE ?"
        args.append(f"%{location.strip()}%")
    if max_price:
        sql += " AND e.price <= ?"
        args.append(float(max_price))
    if text.strip():
        sql += " AND (e.name LIKE ? OR e.description LIKE ?)"
        args.extend([f"%{text.strip()}%"] * 2)
    sql += " ORDER BY e.is_sample ASC, e.created_at DESC, e.id DESC"
    with db() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def my_equipment(owner_id: int) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT id, name, category, location, price, price_unit, available, image FROM equipment "
            "WHERE owner_id = ? ORDER BY id DESC", (owner_id,)).fetchall()
    return [dict(r) for r in rows]


def set_equipment_available(equipment_id: int, owner_id: int, available: bool) -> None:
    with db() as conn:
        conn.execute("UPDATE equipment SET available = ? WHERE id = ? AND owner_id = ?",
                     (1 if available else 0, equipment_id, owner_id))


def delete_equipment(equipment_id: int, owner_id: int) -> None:
    with db() as conn:
        conn.execute("DELETE FROM equipment WHERE id = ? AND owner_id = ?", (equipment_id, owner_id))


def _iso(d: date | str) -> str:
    return d.isoformat() if isinstance(d, date) else str(d)


def booking_quote(price: float, unit: str, start: date, end: date, hours: float | None) -> tuple[float, float]:
    """Return (quantity, total_cost). Day-priced: days inclusive; hour-priced: hours on one date."""
    if end < start:
        raise ValueError("The end date cannot be before the start date.")
    if unit == "day":
        qty = float((end - start).days + 1)
    else:
        if not hours or hours <= 0:
            raise ValueError("Enter the number of hours you need.")
        qty = float(hours)
    return qty, round(qty * price, 2)


def is_slot_free(conn: sqlite3.Connection, equipment_id: int, unit: str, start: date, end: date,
                 hours: float | None) -> bool:
    rows = conn.execute(
        "SELECT start_date, end_date, quantity FROM equipment_bookings WHERE equipment_id = ? AND status = 'Confirmed' "
        "AND start_date <= ? AND end_date >= ?", (equipment_id, _iso(end), _iso(start))).fetchall()
    if unit == "day":
        return not rows
    booked = sum(float(r["quantity"]) for r in rows if r["start_date"] == _iso(start))
    return booked + float(hours or 0) <= HOURLY_CAPACITY_PER_DAY


def create_booking(equipment_id: int, renter_id: int, start: date, end: date, hours: float | None,
                   phone: str, note: str) -> int:
    if start < date.today():
        raise ValueError("Choose today or a future date.")
    if not valid_phone(phone):
        raise ValueError("Enter a valid phone number so the owner can reach you.")
    with db() as conn:
        eq = conn.execute("SELECT id, owner_id, price, price_unit, available, is_sample FROM equipment WHERE id = ?",
                          (equipment_id,)).fetchone()
        if eq is None or not eq["available"]:
            raise ValueError("This equipment is no longer available.")
        if eq["is_sample"] or eq["owner_id"] is None:
            raise ValueError("This is a sample listing and cannot be booked.")
        if eq["owner_id"] == renter_id:
            raise ValueError("You cannot book your own equipment.")
        unit = eq["price_unit"]
        if unit == "hour":
            end = start
        qty, total = booking_quote(eq["price"], unit, start, end, hours)
        if not is_slot_free(conn, equipment_id, unit, start, end, hours):
            raise ValueError("That date is already booked. Try another date.")
        cur = conn.execute(
            "INSERT INTO equipment_bookings (equipment_id, renter_id, start_date, end_date, quantity, total_cost, renter_phone, note)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (equipment_id, renter_id, _iso(start), _iso(end), qty, total, clean_phone(phone), note.strip()[:500]))
        return int(cur.lastrowid)


def bookings_for_renter(renter_id: int) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT b.*, e.name AS equipment_name, e.price_unit, e.contact_phone AS owner_phone, e.location, "
            "f.name AS owner_name FROM equipment_bookings b JOIN equipment e ON e.id = b.equipment_id "
            "LEFT JOIN farmers f ON f.id = e.owner_id WHERE b.renter_id = ? ORDER BY b.id DESC", (renter_id,)).fetchall()
    return [dict(r) for r in rows]


def bookings_for_owner(owner_id: int) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT b.*, e.name AS equipment_name, e.price_unit, f.name AS renter_name FROM equipment_bookings b "
            "JOIN equipment e ON e.id = b.equipment_id JOIN farmers f ON f.id = b.renter_id "
            "WHERE e.owner_id = ? ORDER BY b.id DESC", (owner_id,)).fetchall()
    return [dict(r) for r in rows]


def update_booking_status(booking_id: int, actor_id: int, new_status: str) -> None:
    """Owner: Confirmed / Declined. Renter: Cancelled. Anything else is rejected."""
    if new_status not in BOOKING_STATUSES:
        raise ValueError("Unknown booking status.")
    with db() as conn:
        row = conn.execute(
            "SELECT b.id, b.status, b.renter_id, b.equipment_id, b.start_date, b.end_date, b.quantity, "
            "e.owner_id, e.price_unit FROM equipment_bookings b JOIN equipment e ON e.id = b.equipment_id WHERE b.id = ?",
            (booking_id,)).fetchone()
        if row is None:
            raise ValueError("Booking not found.")
        is_owner, is_renter = row["owner_id"] == actor_id, row["renter_id"] == actor_id
        if new_status in ("Confirmed", "Declined") and not is_owner:
            raise ValueError("Only the equipment owner can do that.")
        if new_status == "Cancelled" and not (is_renter or is_owner):
            raise ValueError("You cannot cancel this booking.")
        if row["status"] in ("Declined", "Cancelled"):
            raise ValueError("This booking is already closed.")
        if new_status == "Confirmed":
            others = conn.execute(
                "SELECT start_date, end_date, quantity FROM equipment_bookings WHERE equipment_id = ? AND status = 'Confirmed' "
                "AND id != ? AND start_date <= ? AND end_date >= ?",
                (row["equipment_id"], booking_id, row["end_date"], row["start_date"])).fetchall()
            if row["price_unit"] == "day" and others:
                raise ValueError("Another confirmed booking already covers these dates.")
            if row["price_unit"] == "hour":
                booked = sum(float(o["quantity"]) for o in others if o["start_date"] == row["start_date"])
                if booked + float(row["quantity"]) > HOURLY_CAPACITY_PER_DAY:
                    raise ValueError("Confirming this would exceed the machine's daily working hours.")
        conn.execute("UPDATE equipment_bookings SET status = ? WHERE id = ?", (new_status, booking_id))


# --------------------------------------------------------------------------- #
# Community
# --------------------------------------------------------------------------- #
def create_post(author_id: int, crop: str, title: str, body: str, images: list[bytes]) -> int:
    title, body = title.strip(), body.strip()
    if len(title) < 5:
        raise ValueError("Give your question a short title (at least 5 characters).")
    if len(body) < 10:
        raise ValueError("Describe the problem in a little more detail (at least 10 characters).")
    prepared = [prepare_image(img) for img in images[:3]]
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO community_posts (author_id, crop, title, body) VALUES (?, ?, ?, ?)",
            (author_id, (crop or "General").strip()[:60], title[:150], body[:4000]))
        post_id = int(cur.lastrowid)
        conn.executemany("INSERT INTO post_images (post_id, data) VALUES (?, ?)", [(post_id, d) for d in prepared])
    return post_id


def list_posts(crop: str | None = None, status: str = "All", text: str = "", limit: int = 10) -> list[dict[str, Any]]:
    sql = ("SELECT p.id, p.author_id, p.crop, p.title, p.body, p.solved, p.created_at, f.name AS author_name, "
           "COALESCE(pr.role, 'Farmer') AS author_role, "
           "(SELECT COUNT(*) FROM post_replies r WHERE r.post_id = p.id) AS reply_count "
           "FROM community_posts p JOIN farmers f ON f.id = p.author_id "
           "LEFT JOIN farmer_profiles pr ON pr.farmer_id = p.author_id WHERE 1=1")
    args: list[Any] = []
    if crop and crop != "All":
        sql += " AND p.crop = ?"
        args.append(crop)
    if status == "Open":
        sql += " AND p.solved = 0"
    elif status == "Solved":
        sql += " AND p.solved = 1"
    if text.strip():
        sql += " AND (p.title LIKE ? OR p.body LIKE ?)"
        args.extend([f"%{text.strip()}%"] * 2)
    sql += " ORDER BY p.id DESC LIMIT ?"
    args.append(int(limit))
    with db() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def count_posts() -> int:
    with db() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM community_posts").fetchone()[0])


def post_images(post_id: int) -> list[bytes]:
    with db() as conn:
        return [bytes(r["data"]) for r in conn.execute(
            "SELECT data FROM post_images WHERE post_id = ? ORDER BY id", (post_id,)).fetchall()]


def add_reply(post_id: int, author_id: int | None, body: str, is_ai: bool = False) -> int:
    body = body.strip()
    if len(body) < 2:
        raise ValueError("Write a reply before posting.")
    with db() as conn:
        if conn.execute("SELECT 1 FROM community_posts WHERE id = ?", (post_id,)).fetchone() is None:
            raise ValueError("This post no longer exists.")
        cur = conn.execute("INSERT INTO post_replies (post_id, author_id, is_ai, body) VALUES (?, ?, ?, ?)",
                           (post_id, None if is_ai else author_id, 1 if is_ai else 0, body[:4000]))
        return int(cur.lastrowid)


def list_replies(post_id: int) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT r.id, r.post_id, r.author_id, r.is_ai, r.body, r.created_at, "
            "COALESCE(f.name, 'AgriMitra AI') AS author_name, COALESCE(pr.role, 'Farmer') AS author_role, "
            "(SELECT COUNT(*) FROM reply_votes v WHERE v.reply_id = r.id) AS helpful "
            "FROM post_replies r LEFT JOIN farmers f ON f.id = r.author_id "
            "LEFT JOIN farmer_profiles pr ON pr.farmer_id = r.author_id WHERE r.post_id = ? ORDER BY r.id", (post_id,)).fetchall()
    return [dict(r) for r in rows]


def toggle_helpful(reply_id: int, farmer_id: int) -> None:
    with db() as conn:
        gone = conn.execute("DELETE FROM reply_votes WHERE reply_id = ? AND farmer_id = ?", (reply_id, farmer_id)).rowcount
        if not gone:
            conn.execute("INSERT OR IGNORE INTO reply_votes (reply_id, farmer_id) VALUES (?, ?)", (reply_id, farmer_id))


def set_solved(post_id: int, author_id: int, solved: bool) -> None:
    with db() as conn:
        conn.execute("UPDATE community_posts SET solved = ? WHERE id = ? AND author_id = ?",
                     (1 if solved else 0, post_id, author_id))


def delete_post(post_id: int, author_id: int) -> None:
    with db() as conn:
        conn.execute("DELETE FROM community_posts WHERE id = ? AND author_id = ?", (post_id, author_id))


def delete_reply(reply_id: int, author_id: int) -> None:
    with db() as conn:
        conn.execute("DELETE FROM post_replies WHERE id = ? AND author_id = ?", (reply_id, author_id))


def format_when(stamp: str) -> str:
    try:
        return datetime.fromisoformat(stamp).strftime("%d %b %Y, %H:%M")
    except (TypeError, ValueError):
        return str(stamp)
