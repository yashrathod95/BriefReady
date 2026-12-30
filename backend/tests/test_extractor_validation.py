import unittest

from pydantic import ValidationError

from backend.extractor import ExtractedItem, ExtractionOutput


class ExtractorValidationTests(unittest.TestCase):
    def test_accepts_valid_builtin_and_custom_categories(self):
        for category in ("pages_and_features", "budget", "handoff_date_2"):
            item = ExtractedItem(category=category, value="A valid value")
            self.assertEqual(item.category, category)

    def test_rejects_missing_required_fields(self):
        for payload in ({"value": "value"}, {"category": "budget"}):
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                ExtractedItem.model_validate(payload)

    def test_rejects_invalid_types_without_coercion(self):
        for field, value in (("category", 7), ("value", ["value"]), ("unclear", "false"),
                             ("target_id", True), ("question", 12), ("source_quote", {})):
            payload = {"category": "budget", "value": "A value", field: value}
            with self.subTest(field=field), self.assertRaises(ValidationError):
                ExtractedItem.model_validate(payload)

    def test_rejects_bad_or_unexpected_categories_and_relations(self):
        for category in ("", "Budget", "two words", "a/b", "x" * 101):
            with self.subTest(category=category), self.assertRaises(ValidationError):
                ExtractedItem(category=category, value="value")
        with self.assertRaises(ValidationError):
            ExtractedItem(category="budget", value="value", relation="overwrite")

    def test_enforces_field_length_limits(self):
        cases = (
            {"category": "x" * 101, "value": "v"},
            {"category": "budget", "value": "v" * 501},
            {"category": "budget", "value": "v", "question": "q" * 501},
            {"category": "budget", "value": "v", "source_quote": "q" * 5001},
            {"category": "budget", "value": "v", "conflict_quote": "q" * 5001},
        )
        for payload in cases:
            with self.subTest(fields=tuple(payload)), self.assertRaises(ValidationError):
                ExtractedItem.model_validate(payload)

    def test_rejects_unknown_fields_and_malformed_output_shape(self):
        with self.assertRaises(ValidationError):
            ExtractedItem(category="budget", value="value", secret="ignored?")
        for payload in ({}, {"items": {}}, {"items": [{"category": "budget"}]}):
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                ExtractionOutput.model_validate(payload)

    def test_caps_number_of_items(self):
        with self.assertRaises(ValidationError):
            ExtractionOutput(items=[{"category": "budget", "value": "v"}] * 51)

    def test_model_json_parser_rejects_malformed_json(self):
        for text in ("", "not json", '{"items": ['):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                ExtractionOutput.model_validate_json(text)


if __name__ == "__main__":
    unittest.main()
