"""Runs every page's code path against a fake Streamlit. This is not a browser test, but it catches
typos, wrong arguments and broken database calls in the page code."""
import io
import runpy
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

import crop_model
import db
from tests.fake_streamlit import FakeStreamlit, Rerun, Stop

ROOT = Path(__file__).resolve().parent.parent


def png(color="green"):
    out = io.BytesIO()
    Image.new("RGB", (60, 40), color).save(out, format="PNG")
    return out.getvalue()


class Upload(io.BytesIO):
    def __init__(self, data, name="photo.png"):
        super().__init__(data)
        self.name = name


class SmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        db.set_db_path(Path(cls.tmp.name) / "smoke.sqlite3")
        crop_model.MODEL_PATH = Path(cls.tmp.name) / "crop.joblib"
        cls._env = patch.dict("os.environ", {}, clear=False)
        cls._env.start()
        for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            import os
            os.environ.pop(name, None)

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()
        cls.tmp.cleanup()

    def setUp(self):
        db.init_db()
        self.st = FakeStreamlit()
        self.patcher = patch.dict(sys.modules, {"streamlit": self.st})
        self.patcher.start()
        for name in [n for n in sys.modules if n == "views" or n.startswith("views.")]:
            del sys.modules[name]
        with db.db() as conn:
            for table in ("post_replies", "community_posts", "equipment_bookings", "farmers"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM equipment WHERE is_sample = 0")
        db.create_farmer_account("Asha Rao", "asha@example.com", "password1")
        db.create_farmer_account("Ravi Kumar", "ravi@example.com", "password2")
        self.asha = db.authenticate_farmer("asha@example.com", "password1")
        self.ravi = db.authenticate_farmer("ravi@example.com", "password2")
        self.st.session_state["farmer"] = self.asha

    def tearDown(self):
        self.patcher.stop()
        for name in [n for n in sys.modules if n == "views" or n.startswith("views.")]:
            del sys.modules[name]

    def page(self, name):
        import importlib
        return importlib.import_module(f"views.{name}")

    def run_page(self, name):
        try:
            self.page(name).render()
        except Rerun:
            return "rerun"
        self.assertEqual(self.st.exceptions, [])
        return "done"

    # --- whole app ---------------------------------------------------------
    def run_app(self):
        try:
            runpy.run_path(str(ROOT / "app.py"), run_name="__main__")
        except (Rerun, Stop):
            pass

    def test_signed_out_user_sees_auth_screen_and_can_sign_in(self):
        self.st.session_state.pop("farmer")
        self.run_app()
        self.assertNotIn("farmer", self.st.session_state)
        self.st.inputs.update({"signin_email": "asha@example.com", "signin_password": "password1"})
        self.st.presses = ["Sign in"]
        self.run_app()
        self.assertEqual(self.st.session_state["farmer"]["email"], "asha@example.com")

    def test_wrong_password_and_lockout(self):
        self.st.session_state.pop("farmer")
        self.st.inputs.update({"signin_email": "asha@example.com", "signin_password": "wrong"})
        for _ in range(5):
            self.st.presses = ["Sign in"]
            self.run_app()
        self.assertNotIn("farmer", self.st.session_state)
        self.assertGreater(self.st.session_state.get("lock_until", 0), 0)

    def test_auth_forms_reject_values_over_field_limits(self):
        self.st.session_state.pop("farmer")
        self.st.inputs.update({"signin_email": "a" * 255, "signin_password": "password"})
        self.st.presses = ["Sign in"]
        self.run_app()
        self.assertIn("Email must be 254 characters or fewer.", self.st.errors)

        self.st.inputs.update({
            "signup_name": "A" * 81,
            "signup_email": "new@example.com",
            "signup_password": "longenough1",
            "signup_confirm_password": "longenough1",
        })
        self.st.presses = ["Create profile"]
        self.run_app()
        self.assertIn("Name must be 80 characters or fewer.", self.st.errors)

    def test_signup_validation_and_success(self):
        self.st.session_state.pop("farmer")
        self.st.inputs.update({"signup_name": "New Farmer", "signup_email": "new@example.com",
                               "signup_password": "short", "signup_confirm_password": "short"})
        self.st.presses = ["Create profile"]
        self.run_app()
        self.assertTrue(any("at least 8" in e for e in self.st.errors))
        self.st.inputs.update({"signup_password": "longenough1", "signup_confirm_password": "longenough1"})
        self.st.presses = ["Create profile"]
        self.run_app()
        self.assertIsNotNone(db.authenticate_farmer("new@example.com", "longenough1"))

    def test_every_page_renders_through_the_app_shell(self):
        for label in ["🏠 Home", "🍃 Leaf Doctor", "🌾 Crop Planner", "🤖 Farm Assistant", "🚜 Equipment Rental",
                      "🛡️ Crop Insurance", "👨‍🌾 Farmer Community"]:
            self.st.inputs["nav_page"] = label
            self.st.exceptions.clear()
            self.run_app()
            self.assertEqual(self.st.exceptions, [], label)

    # --- individual pages --------------------------------------------------
    def test_leaf_doctor_analyses_a_photo_and_remembers_the_scan(self):
        leaf = Image.new("RGB", (224, 224), "#f4f4f4")
        ImageDraw.Draw(leaf).ellipse((36, 16, 188, 208), fill="#347a35")
        out = io.BytesIO(); leaf.save(out, format="PNG")
        self.st.inputs["leaf_photo"] = Upload(out.getvalue())
        self.assertEqual(self.run_page("leaf"), "done")
        self.assertIn("scan", self.st.session_state)

    def test_leaf_doctor_rejects_non_leaf(self):
        self.st.inputs["leaf_photo"] = Upload(png("#659bd1"))
        self.run_page("leaf")
        self.assertTrue(any("does not look like a leaf" in w for w in self.st.warnings))

    def test_crop_planner(self):
        weather = {"place": "Warangal, Telangana", "temperature": 29.0, "humidity": 60.0, "rain_30": 80.0,
                   "rain_7": 10.0, "lat": 18.0, "lon": 79.6}
        self.st.presses = ["Predict best crops"]
        with patch("crop_model.get_weather", return_value=weather):
            self.assertEqual(self.run_page("crop"), "done")
        self.assertEqual(self.st.errors, [])

    def test_crop_planner_reports_unknown_town(self):
        self.st.presses = ["Predict best crops"]
        with patch("crop_model.get_weather", side_effect=ValueError("Location 'x' was not found.")):
            self.run_page("crop")
        self.assertTrue(any("not found" in e for e in self.st.errors))

    def test_farm_assistant_chat_offline_with_and_without_photo(self):
        self.st.inputs["chat_farm_input"] = "How to control aphids?"
        self.assertEqual(self.run_page("assistant_page"), "done")
        self.assertFalse(any("No Gemini API key found" in warning for warning in self.st.warnings))
        history = self.st.session_state["chat_farm"]
        self.assertEqual([m["role"] for m in history], ["user", "assistant"])
        self.assertEqual(history[1]["source"], "offline")
        self.assertIn("Pest management", history[1]["content"])

        self.st.inputs["chat_farm_input"] = "What is on this leaf?"
        self.st.inputs["chat_farm_photo_0"] = Upload(png())
        self.assertEqual(self.run_page("assistant_page"), "rerun")  # uploader is reset after sending
        self.assertEqual(len(self.st.session_state["chat_farm"]), 4)
        self.assertEqual(self.st.session_state["chat_farm_uploader"], 1)

    def test_farm_assistant_uses_groq_without_provider_controls(self):
        self.st.secrets["groq_api_key"] = "fake-groq-key"
        self.st.inputs["chat_farm_input"] = "Best time to sow wheat?"
        with patch("assistant.ask_groq", return_value=("Sow in November.", "groq-test")) as ask:
            self.run_page("assistant_page")
        self.assertEqual(self.st.session_state["chat_farm"][1]["source"], "groq")
        self.assertEqual(ask.call_args.args[0], "fake-groq-key")

    def test_chat_input_sends_a_freeform_message(self):
        self.st.inputs["chat_farm_input"] = "Explain how rain forms."
        self.run_page("assistant_page")
        self.assertEqual(self.st.session_state["chat_farm"][0]["content"], "Explain how rain forms.")

    def test_insurance_page_and_chat(self):
        self.st.presses = ["Check eligibility"]
        self.assertEqual(self.run_page("insurance"), "done")
        self.st.inputs["chat_insurance_input"] = "How do I claim?"
        self.run_page("insurance")
        self.assertIn("72 hours", self.st.session_state["chat_insurance"][1]["content"])

    def test_equipment_list_book_confirm_flow(self):
        # Ravi lists a tractor through the page's database call, Asha books it through the page.
        eid = db.add_equipment(self.ravi["id"], "Swaraj 744 tractor", "Tractor", "45 HP", "Warangal", 600, "hour",
                               "9876543210", png())
        tomorrow = date.today() + timedelta(days=1)
        self.st.inputs.update({f"book_start_{eid}": tomorrow, f"book_hours_{eid}": 3.0,
                               f"book_phone_{eid}": "9123456780"})
        self.st.presses = ["Request booking"]
        self.assertEqual(self.run_page("equipment"), "rerun")
        booking = db.bookings_for_renter(self.asha["id"])[0]
        self.assertEqual((booking["total_cost"], booking["status"]), (1800.0, "Pending"))
        self.assertIn("Request #", self.st.session_state["_flash"][1])

        # The owner sees and confirms the request.
        self.st.session_state["farmer"] = self.ravi
        self.st.presses = ["Confirm"]
        self.assertEqual(self.run_page("equipment"), "rerun")
        self.assertEqual(db.bookings_for_owner(self.ravi["id"])[0]["status"], "Confirmed")

    def test_equipment_listing_form(self):
        self.st.inputs.update({"Equipment name": "Rotavator 6ft", "Contact phone": "9876543210", "Town / district": "Warangal",
                               "Photo (optional)": Upload(png())})
        self.st.presses = ["List equipment"]
        self.assertEqual(self.run_page("equipment"), "rerun")
        self.assertEqual(db.my_equipment(self.asha["id"])[0]["name"], "Rotavator 6ft")

    def test_equipment_listing_form_shows_validation_error(self):
        self.st.presses = ["List equipment"]
        self.run_page("equipment")
        self.assertTrue(any("name" in e.lower() for e in self.st.errors))

    def test_community_post_reply_and_solve(self):
        title_label = "Title"
        self.st.inputs.update({title_label: "Yellow spots on cotton",
                               "Describe the problem (when it started, weather, what you tried)": "Spots appeared after heavy rain.",
                               "Photos (up to 3)": [Upload(png()), Upload(png("red"))]})
        self.st.presses = ["Post"]
        self.assertEqual(self.run_page("community"), "rerun")
        post = db.list_posts()[0]
        self.assertEqual(len(db.post_images(post["id"])), 2)

        self.st.session_state["farmer"] = self.ravi
        self.st.inputs = {f"reply_text_{post['id']}": "Improve drainage and spray copper oxychloride."}
        self.st.presses = ["Reply"]
        self.assertEqual(self.run_page("community"), "rerun")
        self.assertEqual(len(db.list_replies(post["id"])), 1)

        self.st.session_state["farmer"] = self.asha
        self.st.inputs = {}
        self.assertEqual(self.run_page("community"), "done")
        self.st.presses = ["Mark solved"]
        self.assertEqual(self.run_page("community"), "rerun")
        self.assertEqual(db.list_posts(status="Solved")[0]["id"], post["id"])

    def test_community_ai_suggestion_needs_a_key_and_is_saved_when_available(self):
        pid = db.create_post(self.asha["id"], "Rice", "Brown tips on rice", "Leaf tips are drying from the edge.", [])
        self.st.presses = ["Get AI suggestion"]
        self.assertEqual(self.run_page("community"), "rerun")
        self.assertEqual(db.list_replies(pid), [])
        self.assertIn("_flash", self.st.session_state)

        self.st.session_state["pasted_api_key"] = "fake-key"
        self.st.presses = ["Get AI suggestion"]
        with patch("assistant.ask_gemini", return_value=("Check nitrogen and water.", "gemini-3.8-flash")):
            self.assertEqual(self.run_page("community"), "rerun")
        self.assertTrue(db.list_replies(pid)[0]["is_ai"])


if __name__ == "__main__":
    unittest.main()
