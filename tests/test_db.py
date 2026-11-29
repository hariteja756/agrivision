import hashlib
import io
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from PIL import Image

import db


def png_bytes(color="green", size=(40, 30)):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


class DbTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db.set_db_path(Path(self.tmp.name) / "test.sqlite3")
        db.init_db()
        db.create_farmer_account("Owner One", "owner@example.com", "password1")
        db.create_farmer_account("Renter Two", "renter@example.com", "password2")
        self.owner = db.authenticate_farmer("owner@example.com", "password1")
        self.renter = db.authenticate_farmer("renter@example.com", "password2")

    def tearDown(self):
        self.tmp.cleanup()


class AccountTests(DbTestCase):
    def test_duplicate_email_rejected_case_insensitive(self):
        self.assertFalse(db.create_farmer_account("X", "OWNER@example.com", "password1"))

    def test_wrong_password_and_unknown_email(self):
        self.assertIsNone(db.authenticate_farmer("owner@example.com", "nope"))
        self.assertIsNone(db.authenticate_farmer("ghost@example.com", "password1"))

    def test_existing_accounts_from_older_versions_still_sign_in(self):
        """The old app stored PBKDF2-SHA256 (600k iterations, 16-byte salt); that format must keep working."""
        salt = b"0123456789abcdef"
        digest = hashlib.pbkdf2_hmac("sha256", "oldpassword".encode(), salt, 600000)
        with db.db() as conn:
            conn.execute("INSERT INTO farmers (name, email, password_salt, password_hash) VALUES (?,?,?,?)",
                         ("Hari", "hari@example.com", salt, digest))
        self.assertEqual(db.authenticate_farmer("hari@example.com", "oldpassword")["name"], "Hari")

    def test_profile_roundtrip_and_role_validation(self):
        db.update_profile(self.owner["id"], "Agriculture expert", "Warangal", "98765 43210")
        profile = db.get_profile(self.owner["id"])
        self.assertEqual((profile["role"], profile["district"], profile["phone"]),
                         ("Agriculture expert", "Warangal", "9876543210"))
        db.update_profile(self.owner["id"], "Hacker", "", "")
        self.assertEqual(db.get_profile(self.owner["id"])["role"], "Farmer")


class ImageTests(unittest.TestCase):
    def test_prepare_image_shrinks_and_returns_jpeg(self):
        big = io.BytesIO()
        Image.new("RGB", (3000, 2000), "blue").save(big, format="PNG")
        out = Image.open(io.BytesIO(db.prepare_image(big.getvalue())))
        self.assertEqual(out.format, "JPEG")
        self.assertLessEqual(max(out.size), db.MAX_IMAGE_SIDE)

    def test_rejects_non_images(self):
        with self.assertRaises(ValueError):
            db.prepare_image(b"not an image")


class EquipmentTests(DbTestCase):
    def add(self, unit="day", price=500, name="Tractor 45HP"):
        return db.add_equipment(self.owner["id"], name, "Tractor", "Good", "Warangal", price, unit, "9876543210", png_bytes())

    def test_samples_are_seeded_once_and_not_bookable(self):
        samples = [e for e in db.search_equipment() if e["is_sample"]]
        self.assertEqual(len(samples), len(db.SAMPLE_EQUIPMENT))
        db.init_db()
        self.assertEqual(len([e for e in db.search_equipment() if e["is_sample"]]), len(samples))
        with self.assertRaises(ValueError):
            db.create_booking(samples[0]["id"], self.renter["id"], date.today(), date.today(), 2, "9876543210", "")

    def test_validation(self):
        with self.assertRaises(ValueError):
            db.add_equipment(self.owner["id"], "", "Tractor", "", "Warangal", 500, "day", "9876543210", None)
        with self.assertRaises(ValueError):
            db.add_equipment(self.owner["id"], "T", "Tractor", "", "Warangal", 0, "day", "9876543210", None)
        with self.assertRaises(ValueError):
            db.add_equipment(self.owner["id"], "T", "Tractor", "", "Warangal", 100, "day", "123", None)

    def test_search_filters(self):
        self.add(price=500, name="Mahindra tractor")
        db.add_equipment(self.owner["id"], "Knapsack sprayer", "Sprayer", "", "Hanamkonda", 150, "day", "9876543210", None)
        names = lambda **kw: {e["name"] for e in db.search_equipment(**kw) if not e["is_sample"]}
        self.assertEqual(names(category="Sprayer"), {"Knapsack sprayer"})
        self.assertEqual(names(location="Warangal"), {"Mahindra tractor"})
        self.assertEqual(names(max_price=200), {"Knapsack sprayer"})
        self.assertEqual(names(text="mahindra"), {"Mahindra tractor"})

    def test_daily_booking_cost_and_conflict(self):
        eid = self.add("day", 500)
        start = date.today() + timedelta(days=2)
        bid = db.create_booking(eid, self.renter["id"], start, start + timedelta(days=2), None, "9876543210", "")
        booking = db.bookings_for_renter(self.renter["id"])[0]
        self.assertEqual((booking["quantity"], booking["total_cost"], booking["status"]), (3.0, 1500.0, "Pending"))
        db.update_booking_status(bid, self.owner["id"], "Confirmed")
        with self.assertRaisesRegex(ValueError, "already booked"):
            db.create_booking(eid, self.renter["id"], start + timedelta(days=1), start + timedelta(days=3), None, "9876543210", "")
        db.create_booking(eid, self.renter["id"], start + timedelta(days=3), start + timedelta(days=3), None, "9876543210", "")

    def test_hourly_booking_capacity(self):
        eid = self.add("hour", 700)
        day = date.today() + timedelta(days=1)
        first = db.create_booking(eid, self.renter["id"], day, day, 6, "9876543210", "")
        self.assertEqual(db.bookings_for_renter(self.renter["id"])[0]["total_cost"], 4200.0)
        db.update_booking_status(first, self.owner["id"], "Confirmed")
        with self.assertRaisesRegex(ValueError, "already booked"):
            db.create_booking(eid, self.renter["id"], day, day, 5, "9876543210", "")
        db.create_booking(eid, self.renter["id"], day, day, 4, "9876543210", "")

    def test_booking_rules(self):
        eid = self.add()
        tomorrow = date.today() + timedelta(days=1)
        with self.assertRaisesRegex(ValueError, "own equipment"):
            db.create_booking(eid, self.owner["id"], tomorrow, tomorrow, None, "9876543210", "")
        with self.assertRaisesRegex(ValueError, "future"):
            db.create_booking(eid, self.renter["id"], date.today() - timedelta(days=1), tomorrow, None, "9876543210", "")
        with self.assertRaisesRegex(ValueError, "end date"):
            db.booking_quote(500, "day", tomorrow, date.today(), None)
        with self.assertRaisesRegex(ValueError, "phone"):
            db.create_booking(eid, self.renter["id"], tomorrow, tomorrow, None, "12", "")

    def test_only_owner_can_confirm_and_renter_can_cancel(self):
        eid = self.add()
        tomorrow = date.today() + timedelta(days=1)
        bid = db.create_booking(eid, self.renter["id"], tomorrow, tomorrow, None, "9876543210", "")
        with self.assertRaises(ValueError):
            db.update_booking_status(bid, self.renter["id"], "Confirmed")
        db.update_booking_status(bid, self.renter["id"], "Cancelled")
        with self.assertRaisesRegex(ValueError, "closed"):
            db.update_booking_status(bid, self.owner["id"], "Confirmed")

    def test_paused_and_deleted_listings(self):
        eid = self.add()
        db.set_equipment_available(eid, self.owner["id"], False)
        self.assertNotIn(eid, [e["id"] for e in db.search_equipment()])
        db.set_equipment_available(eid, self.renter["id"], True)  # not the owner: ignored
        self.assertNotIn(eid, [e["id"] for e in db.search_equipment()])
        db.delete_equipment(eid, self.owner["id"])
        self.assertEqual(db.my_equipment(self.owner["id"]), [])


class CommunityTests(DbTestCase):
    def test_post_reply_vote_solve_delete(self):
        pid = db.create_post(self.owner["id"], "Cotton", "Yellow spots on leaves", "Started after the rain last week.",
                             [png_bytes(), png_bytes("red")])
        self.assertEqual(len(db.post_images(pid)), 2)
        rid = db.add_reply(pid, self.renter["id"], "Try a copper fungicide and improve drainage.")
        db.add_reply(pid, None, "AI suggestion text", is_ai=True)
        replies = db.list_replies(pid)
        self.assertEqual([r["author_name"] for r in replies], ["Renter Two", "AgriMitra AI"])
        db.toggle_helpful(rid, self.owner["id"])
        self.assertEqual(db.list_replies(pid)[0]["helpful"], 1)
        db.toggle_helpful(rid, self.owner["id"])
        self.assertEqual(db.list_replies(pid)[0]["helpful"], 0)

        db.set_solved(pid, self.renter["id"], True)  # not the author: ignored
        self.assertEqual(db.list_posts(status="Solved"), [])
        db.set_solved(pid, self.owner["id"], True)
        self.assertEqual(len(db.list_posts(status="Solved")), 1)
        self.assertEqual(db.list_posts(crop="Cotton")[0]["reply_count"], 2)

        db.delete_post(pid, self.renter["id"])  # not the author: ignored
        self.assertEqual(db.count_posts(), 1)
        db.delete_post(pid, self.owner["id"])
        self.assertEqual(db.count_posts(), 0)

    def test_validation_and_search(self):
        with self.assertRaises(ValueError):
            db.create_post(self.owner["id"], "Rice", "Hi", "short", [])
        db.create_post(self.owner["id"], "Rice", "Brown tips on rice", "Leaf tips are drying from the edges.", [])
        self.assertEqual(len(db.list_posts(text="drying")), 1)
        self.assertEqual(db.list_posts(text="zzz"), [])
        with self.assertRaises(ValueError):
            db.add_reply(9999, self.owner["id"], "orphan reply")

    def test_deleting_an_account_cascades(self):
        pid = db.create_post(self.owner["id"], "Rice", "Brown tips on rice", "Leaf tips are drying.", [png_bytes()])
        with db.db() as conn:
            conn.execute("DELETE FROM farmers WHERE id = ?", (self.owner["id"],))
        self.assertEqual(db.count_posts(), 0)
        self.assertEqual(db.post_images(pid), [])


if __name__ == "__main__":
    unittest.main()
