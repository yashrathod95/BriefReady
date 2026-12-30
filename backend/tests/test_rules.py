import unittest

from backend.rules import apply_deterministic_rules, quote_exists_in_message
from backend.schemas import BriefItem, Label


class RuleTests(unittest.TestCase):
    def test_quote_must_exist_in_original_message(self):
        self.assertTrue(quote_exists_in_message("menu and contact page", "Need a menu and contact page."))
        self.assertFalse(quote_exists_in_message("online payment", "Need a menu and contact page."))

    def test_vague_requirement_is_not_confirmed(self):
        items = [
            BriefItem(
                category="visual_style",
                value="Modern look",
                label=Label.CONFIRMED,
                source_quote="modern",
            )
        ]
        verified, questions, _ = apply_deterministic_rules("Make it modern.", items)
        self.assertEqual(verified[0].label, Label.DRAFT)
        self.assertTrue(any(q.related_item_category == "visual_style" for q in questions))

    def test_missing_categories_generate_questions(self):
        verified, questions, _ = apply_deterministic_rules("Please build a bakery website.", [])
        missing = {item.category for item in verified if item.label == Label.MISSING}
        self.assertIn("launch_date", missing)
        self.assertTrue(questions)


if __name__ == "__main__":
    unittest.main()
