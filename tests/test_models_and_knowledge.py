import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageDraw

import assistant
import crop_model
import insurance_data as ins
import knowledge
import leaf_model
from gemini_client import GeminiError


class CropModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        crop_model.MODEL_PATH = Path(cls.tmp.name) / "crop.joblib"
        cls.model = crop_model.load_crop_model()  # trains and caches

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_crop_is_recovered_from_its_own_profile(self):
        for crop, info in crop_model.CROPS.items():
            values = [(lo + hi) / 2 for lo, hi in info["ranges"]]
            top = crop_model.recommend(self.model, info["soils"][0], info["seasons"][0], values, top=3)
            self.assertIn(crop, [t["crop"] for t in top], crop)

    def test_model_is_cached_small_and_reloadable(self):
        self.assertTrue(crop_model.MODEL_PATH.exists())
        self.assertLess(crop_model.MODEL_PATH.stat().st_size, 30_000_000)
        self.assertEqual(list(crop_model.load_crop_model().classes_), list(self.model.classes_))

    def test_corrupt_cache_is_retrained(self):
        crop_model.MODEL_PATH.write_bytes(b"garbage")
        self.assertIsNotNone(crop_model.load_crop_model())
        self.assertGreater(crop_model.MODEL_PATH.stat().st_size, 1000)

    def test_unknown_season_averages_all_seasons(self):
        picks = crop_model.recommend(self.model, "Red", None, [50, 50, 50, 28, 70, 6.5, 120])
        self.assertEqual(len(picks), 3)
        self.assertAlmostEqual(sum(p["score"] for p in picks) <= 1.0 + 1e-9, True)

    def test_fit_notes_flag_out_of_range_inputs(self):
        notes = crop_model.explain_fit("rice", [10, 50, 40, 28, 85, 6.0, 200], "Mountain", "Rabi")
        text = " ".join(notes)
        self.assertIn("Nitrogen", text)
        self.assertIn("Mountain", text)
        self.assertIn("Rabi", text)

    @patch("crop_model.requests.get")
    def test_weather_parsing(self, get):
        geo = Mock(); geo.json.return_value = {"results": [{"name": "Warangal", "admin1": "Telangana", "latitude": 18.0, "longitude": 79.6}]}
        forecast = Mock(); forecast.json.return_value = {
            "current": {"temperature_2m": 29.5, "relative_humidity_2m": 61},
            "daily": {"precipitation_sum": [1.0] * 30 + [2.0] * 7}}
        get.side_effect = [geo, forecast]
        w = crop_model.get_weather("Warangal")
        self.assertEqual((w["rain_30"], w["rain_7"], w["place"]), (30.0, 14.0, "Warangal, Telangana"))

    @patch("crop_model.requests.get")
    def test_unknown_place_message(self, get):
        empty = Mock(); empty.json.return_value = {}
        get.return_value = empty
        with self.assertRaisesRegex(ValueError, "not found"):
            crop_model.get_weather("Nowhereville")


class LeafModelTests(unittest.TestCase):
    def test_shipped_model_matches_feature_space(self):
        model = leaf_model.load_leaf_model()
        self.assertEqual(model.n_features_in_, 6)

    def test_fallback_training_data_is_usable(self):
        X, y = leaf_model._synthetic_leaf_training()
        self.assertEqual(X.shape[1], 6)
        self.assertEqual(set(y), set(leaf_model.GUIDANCE))

    def test_non_leaf_is_rejected_and_leaf_is_analysed(self):
        model = leaf_model.load_leaf_model()
        blue = Image.new("RGB", (224, 224), "#659bd1")
        self.assertFalse(leaf_model.analyze_leaf(model, blue, "rice")["ok"])
        leaf = Image.new("RGB", (224, 224), "#f4f4f4")
        ImageDraw.Draw(leaf).ellipse((36, 16, 188, 208), fill="#347a35")
        result = leaf_model.analyze_leaf(model, leaf, "tomato")
        self.assertTrue(result["ok"])
        self.assertIn(result["condition"], leaf_model.GUIDANCE)
        self.assertAlmostEqual(sum(p for _, p in result["top"]) <= 1.0 + 1e-9, True)


class InsuranceTests(unittest.TestCase):
    def test_premium(self):
        self.assertEqual(ins.farmer_premium(50000, 2, 2.0), {"sum_insured": 100000.0, "premium": 2000.0})
        with self.assertRaises(ValueError):
            ins.farmer_premium(-1, 1, 2)

    def test_eligibility_verdicts(self):
        base = dict(state_runs_pmfby="Yes", crop_notified="Yes", farmer_type="Owner-cultivator", has_land_proof=True,
                    has_bank_account=True, has_aadhaar=True, crop_sown_or_planned=True, before_cutoff="Yes")
        self.assertIn("can apply", ins.check_eligibility(**base)["verdict"])
        self.assertIn("after a few checks", ins.check_eligibility(**{**base, "has_aadhaar": False})["verdict"])
        blocked = ins.check_eligibility(**{**base, "before_cutoff": "No"})
        self.assertIn("Probably not", blocked["verdict"])
        self.assertTrue(blocked["blockers"])
        tenant = ins.check_eligibility(**{**base, "farmer_type": "Tenant / sharecropper"})
        self.assertTrue(any("lease" in t for t in tenant["todo"]))


class KnowledgeTests(unittest.TestCase):
    def test_word_boundaries(self):
        self.assertNotIn("Soil health", knowledge.local_answer("aphids on my tomato"))
        self.assertNotIn("**Rice**", knowledge.local_answer("what is the price of cotton"))
        self.assertIn("**Rice**", knowledge.local_answer("fertilizer for paddy"))

    def test_insurance_and_equipment_topics(self):
        self.assertIn("72 hours", knowledge.local_answer("how do I claim crop insurance"))
        self.assertIn("Documents", knowledge.local_answer("insurance documents required"))
        self.assertIn("Equipment Rental", knowledge.local_answer("how to rent a tractor"))

    def test_fallback_and_scan(self):
        self.assertIn("I can help with", knowledge.local_answer("hello"))
        self.assertIn("Tomato", knowledge.local_answer("what about my leaf result", scan="Tomato looks like Early Blight"))


class AssistantTests(unittest.TestCase):
    def test_key_priority(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "env-key"}, clear=False):
            self.assertEqual(assistant.get_api_key({"gemini_api_key": "secret-key"}), "env-key")
            self.assertEqual(assistant.get_api_key({"gemini_api_key": "secret-key"}, "pasted"), "pasted")
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(assistant.get_api_key({"gemini_api_key": "secret-key"}), "secret-key")
            self.assertIsNone(assistant.get_api_key({"gemini_api_key": "replace-with-your-gemini-api-key"}))
            self.assertIsNone(assistant.get_api_key(None))

    def test_no_key_still_answers_offline(self):
        reply = assistant.ask([], "How to control aphids?", api_key=None)
        self.assertEqual(reply.source, "offline")
        self.assertIn("Pest management", reply.text)
        self.assertIn("No Gemini API key", reply.warning)

    @patch("assistant.ask_gemini")
    def test_gemini_success(self, ask_gemini):
        ask_gemini.return_value = ("Use neem oil.", "gemini-3.8-flash")
        reply = assistant.ask([], "aphids?", api_key="k", scan="Tomato healthy")
        self.assertEqual((reply.source, reply.text, reply.warning), ("gemini", "Use neem oil.", None))
        self.assertIn("Tomato healthy", ask_gemini.call_args.args[5])

    @patch("assistant.ask_gemini")
    def test_gemini_failure_falls_back_with_reason(self, ask_gemini):
        ask_gemini.side_effect = GeminiError("Gemini's free quota or rate limit was reached. (HTTP 429)", 429)
        reply = assistant.ask([], "How to control aphids?", api_key="k")
        self.assertEqual(reply.source, "offline")
        self.assertIn("429", reply.warning)
        self.assertIn("Pest management", reply.text)

    @patch("assistant.ask_gemini")
    def test_connection_test(self, ask_gemini):
        ask_gemini.return_value = ("ready", "gemini-3.8-flash")
        self.assertTrue(assistant.test_connection("k")[0])
        ask_gemini.side_effect = GeminiError("bad key", 400)
        self.assertEqual(assistant.test_connection("k"), (False, "bad key"))
        self.assertFalse(assistant.test_connection(None)[0])

    def test_groq_key_and_model_configuration(self):
        with patch.dict("os.environ", {"GROQ_API_KEY": "env-groq-key", "GROQ_MODEL": "custom-model"}):
            self.assertEqual(assistant.get_provider_api_key("groq"), "env-groq-key")
            self.assertEqual(assistant.get_provider_api_key("groq", {"groq_api_key": "secret"}, "pasted"),
                             "pasted")
            self.assertEqual(assistant.get_provider_model("groq"), "custom-model")

    @patch("assistant.ask_groq")
    def test_groq_success_and_connection(self, ask_groq):
        ask_groq.return_value = ("Check soil moisture.", "llama-3.3-70b-versatile")
        reply = assistant.ask([], "Why are leaves wilting?", api_key="k", provider="groq")
        self.assertEqual((reply.source, reply.text), ("groq", "Check soil moisture."))
        self.assertTrue(assistant.test_connection("k", provider="groq")[0])


if __name__ == "__main__":
    unittest.main()
