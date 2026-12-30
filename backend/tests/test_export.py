from markdown_it import MarkdownIt

from backend import main
from backend.schemas import DeliveryRequest
from backend.tests.test_backend import BackendTests, said

NASTY = "Page <script> *bold* [link](x) | # `tick` ``` fence & ₹5\nsecond line"


class ExportTests(BackendTests):
    def export(self):
        return main.export_brief(self.id).body.decode()

    def deliver(self, category, status="done"):
        return main.update_delivery(self.id, self.item(category).id, DeliveryRequest(delivery_status=status))

    def test_statuses_conflicts_and_history_are_complete(self):
        self.reply("We can spend 40k.", said("budget", "40k", "We can spend 40k."))
        self.edit("definition_of_done", "Works on mobile")
        self.reply("Launch on 15 January.", said("launch_date", "15 January", "Launch on 15 January."))
        md = self.export()
        for text in ("**CONFIRMED**", "**DRAFT**", "**MISSING**", "Pending conflicting value: 40k",
                     "“Budget is 50k.”", "“We can spend 40k.”", "## Clarification questions",
                     "## Definition of Done", "## Deliverables checklist", "## Version history",
                     "(client reply)", "(manual edit)"):
            self.assertIn(text, md)
        for version in main.get_brief_versions(self.id):
            self.assertIn(version["created_at"], md)
        for item in main._load_brief(self.id).items:
            self.assertIn(f"(#{item.id})", md)

    def test_historical_quote_survives_replacement(self):
        self.reply("Actually, make it 40k.", said("budget", "40k", "Actually, make it 40k.", relation="replaces"))
        md = self.export()
        self.assertIn("**CONFIRMED**", md)
        self.assertIn("Previous client quote: “Budget is 50k.”", md)

    def test_deleted_requirement_and_evidence_remain_in_markdown_history(self):
        item = self.item("budget")
        main.delete_requirement(self.id, item.id)
        md = self.export()
        self.assertIn(f"Deleted requirement #{item.id}: 50k", md)
        self.assertIn("Preserved evidence (supports): “Budget is 50k.”", md)

    def test_special_characters_and_multiline_stay_inert(self):
        self.reply(NASTY, said("pages_and_features", "Page <script> *bold*", "Page <script> *bold*"))
        md = self.export()
        tokens = MarkdownIt("commonmark").parse(md)
        self.assertTrue(any(t.type == "fence" and NASTY in t.content for t in tokens))
        inline = [c.type for t in tokens if t.type == "inline" for c in t.children]
        self.assertFalse({"html_inline", "link_open", "code_inline"} & set(inline))
        self.assertNotIn("html_block", [t.type for t in tokens])
        headings = [tokens[n + 1].content for n, t in enumerate(tokens) if t.type == "heading_open" and t.tag == "h2"]
        self.assertEqual(headings, ["Original client message", "Requirements", "Definition of Done",
                                    "Deliverables checklist", "Clarification questions", "Version history"])

    def test_only_delivered_work_is_checked_and_it_persists(self):
        self.edit("pages_and_features", "Menu page")
        self.assertNotIn("[x]", self.export())
        label = self.item("pages_and_features").label
        self.deliver("pages_and_features")
        self.assertEqual((self.item("pages_and_features").delivery_status, self.item("pages_and_features").label),
                         ("done", label))
        self.assertEqual(self.export().count("- [x]"), 1)
        count = len(main.get_brief_versions(self.id))
        self.deliver("pages_and_features")  # no change, no entry
        self.assertEqual(len(main.get_brief_versions(self.id)), count)
        self.edit("pages_and_features", "Menu and gallery page")
        self.assertEqual(self.item("pages_and_features").delivery_status, "not_started")
        self.assertIn("Delivery: Delivered → Not Started", self.export())

    def test_missing_and_non_work_rows_cannot_be_delivered(self):
        for category in ("definition_of_done", "budget"):
            with self.assertRaises(main.HTTPException):
                self.deliver(category)


# Run each inherited backend test once, in its own module only.
for _name in [n for n in dir(BackendTests) if n.startswith("test_")]:
    setattr(ExportTests, _name, None)
del BackendTests
