import copy
import json
import tempfile
import unittest
from pathlib import Path

from grox_review import assess_review, packet_errors, prepare_review
from grox_review.__main__ import read_json
from grox_review.core import content_hash, utc


class EditorialReviewTests(unittest.TestCase):
    def setUp(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        self.packet = read_json(examples / "synthetic-edition.json")
        self.review = read_json(examples / "synthetic-review.json")
        self.clock = utc("2025-01-18T10:00:00Z")

    def assess(self):
        return assess_review(self.packet, self.review, now=self.clock)

    def test_synthetic_review_passes(self):
        self.assertEqual(self.assess()["status"], "review_record_checks_pass")

    def test_preparation_is_pending(self):
        pending = prepare_review(self.packet)
        self.assertEqual(pending["decision"], "pending")
        self.assertEqual(pending["packet_sha256"], content_hash(self.packet))
        self.assertEqual(assess_review(self.packet, pending, now=self.clock)["status"], "held")

    def test_formatting_and_key_order_not_material(self):
        alternate = dict(reversed(list(self.packet.items())))
        self.assertEqual(content_hash(alternate), content_hash(self.packet))

    def test_rewrite_invalidates_approval(self):
        self.packet["claims"][0]["text"] += " Changed."
        self.assertIn("does not match", self.assess()["blockers"][0])

    def test_replacing_source_invalidates_approval(self):
        self.packet["sources"][0]["url"] = "https://example.net/another-source"
        self.assertIn("does not match", self.assess()["blockers"][0])

    def test_post_cutoff_publication_is_rejected(self):
        self.packet["sources"][0]["published_at_utc"] = "2025-01-18T09:00:01Z"
        self.assertTrue(any("published after cutoff" in blocker for blocker in packet_errors(self.packet)))

    def test_report_time_does_not_backfill_missing_quote(self):
        self.packet["sources"][0]["observed_at_utc"] = None
        self.packet["claims"][0]["observation_time_utc"] = self.packet["sources"][0]["published_at_utc"]
        self.assertTrue(any("exact observation time" in blocker for blocker in packet_errors(self.packet)))

    def test_invalid_source_reference_is_rejected(self):
        self.packet["claims"][0]["source_ids"] = ["ghost"]
        self.assertTrue(any("source_ids" in blocker for blocker in packet_errors(self.packet)))

    def test_missing_decision_and_numeric_check_do_not_pass(self):
        self.review["source_use"].pop("market-bulletin")
        self.review["checks"]["facts_and_numbers"] = 1
        blockers = self.assess()["blockers"]
        self.assertTrue(any("source-use decision" in x for x in blockers))
        self.assertTrue(any("facts_and_numbers" in x for x in blockers))

    def test_future_review_is_held(self):
        self.review["reviewed_at_utc"] = "2025-01-18T10:00:01Z"
        self.assertEqual(self.assess()["status"], "held")

    def test_denied_or_unknown_reuse_is_held(self):
        for decision in ("not_allowed", "unknown"):
            with self.subTest(decision=decision):
                self.review["source_use"]["market-bulletin"] = decision
                self.assertEqual(self.assess()["status"], "held")

    def test_review_without_independence_is_held(self):
        self.review["independent_review"] = False
        self.assertEqual(self.assess()["status"], "held")

    def test_credential_bearing_and_private_source_urls_are_held(self):
        for url in ("https://name@example.org/quote", "http://example.org/quote",
                    "https://example.org/report?debug=1", "https://127.0.0.1/report"):
            with self.subTest(url=url):
                modified = copy.deepcopy(self.packet)
                modified["sources"][0]["url"] = url
                self.assertTrue(any("public-style HTTPS" in x for x in packet_errors(modified)))

    def test_duplicate_json_keys_and_nonfinite_literals_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "bad.json"
            for invalid in ('{"id":1,"id":2}', '{"value":NaN}'):
                sample.write_text(invalid, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_json(sample)

    def test_nonfinite_review_values_are_rejected(self):
        self.review["notes"] = [float("inf")]
        self.assertIn("finite UTF-8 JSON", self.assess()["blockers"][0])

    def test_release_at_cutoff_is_eligible(self):
        self.packet["sources"][0]["published_at_utc"] = self.packet["cutoff_utc"]
        self.assertEqual(packet_errors(self.packet), [])

    def test_no_mutation(self):
        before = (content_hash(self.packet), content_hash(self.review))
        self.assess()
        self.assertEqual(before, (content_hash(self.packet), content_hash(self.review)))


if __name__ == "__main__":
    unittest.main()
