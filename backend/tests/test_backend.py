import json
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from backend import database, extractor, main
from backend.extractor import ExtractedItem, ExtractionError
from backend.schemas import (AddItemRequest, ClientReplyRequest, CreateBriefRequest, UpdateItemRequest)


def said(category, value, quote, **kw):
    return ExtractedItem(category=category, value=value, source_quote=quote, **kw)


def fake_sdk():
    """Stand-in SDK whose client always fails, so this test needs no google-genai install."""
    google, genai = types.ModuleType("google"), types.ModuleType("google.genai")

    def client(**_):
        raise RuntimeError("down")

    genai.Client, genai.types, google.genai = client, types.ModuleType("google.genai.types"), genai
    return {"google": google, "google.genai": genai, "google.genai.types": genai.types}


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.db"
        patcher = patch.object(database, "DB_PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        database.init_db()
        text = "Budget is 50k."
        with patch.object(main, "extract_items_from_text", return_value=([said("budget", "50k", text)], "gemini")):
            self.id = main.create_brief(CreateBriefRequest(original_text=text)).id

    def item(self, category, brief=None):
        return next(i for i in (brief or main._load_brief(self.id)).items if i.category == category)

    def reply(self, text, *items):
        with patch.object(main, "extract_items_from_text", return_value=(list(items), "gemini")):
            return main.merge_client_reply(self.id, ClientReplyRequest(reply_text=text))

    def reply_to(self, brief_id, text, *items):
        with patch.object(main, "extract_items_from_text", return_value=(list(items), "gemini")):
            return main.merge_client_reply(brief_id, ClientReplyRequest(reply_text=text))

    def edit(self, category, value):
        return main.update_item(self.id, self.item(category).id, UpdateItemRequest(value=value))

    def dump(self):
        c = sqlite3.connect(self.path)
        out = list(c.iterdump())
        c.close()
        return out

    def test_reply_keeps_ids_and_manual_edits(self):
        self.edit("definition_of_done", "Works on mobile")
        ids = {i.id for i in main._load_brief(self.id).items}
        brief = self.reply("Launch on 15 January.", said("launch_date", "15 January", "Launch on 15 January."))
        self.assertEqual({i.id for i in brief.items}, ids)
        self.assertEqual(self.item("definition_of_done").value, "Works on mobile")
        self.assertEqual(self.item("launch_date").label.value, "CONFIRMED")

    def test_manual_edit_is_draft_versioned_and_keeps_quote(self):
        brief = self.edit("budget", "45k")
        item = self.item("budget", brief)
        self.assertEqual((item.label.value, item.source, item.source_quote), ("DRAFT", "manual", None))
        self.assertIn({"quote": "Budget is 50k.", "relation": "superseded"}, item.evidence)
        self.assertNotIn(item.id, [q.id for q in brief.questions])
        before = self.dump()
        self.edit("budget", "45k")
        self.assertEqual(self.dump(), before)
        self.assertEqual(len(main.get_brief_versions(self.id)), 2)

    def test_empty_value_does_not_break_brief(self):
        self.assertEqual(self.item("budget", self.edit("budget", "  ")).label.value, "MISSING")

    def test_oversized_value_rejected(self):
        with self.assertRaises(ValidationError):
            UpdateItemRequest(value="x" * 501)

    def test_replacement_keeps_old_value_and_quote(self):
        result = self.reply("Actually, make it 40k.", said("budget", "40k", "Actually, make it 40k.", relation="replaces"))
        self.assertEqual(result.reply_outcome, "updated")
        item = self.item("budget")
        self.assertEqual((item.value, item.label.value), ("40k", "CONFIRMED"))
        change = next(c for c in main.get_brief_versions(self.id)[0]["changes"] if c["field"] == "value")
        self.assertEqual((change["old"], change["old_quote"]), ("50k", "Budget is 50k."))

    def test_reply_that_changes_no_requirement_is_audited_as_no_change(self):
        before = self.dump()
        result = self.reply("Thanks, I will review this.")
        self.assertEqual(result.reply_outcome, "no_change")
        self.assertEqual(self.item("budget").value, "50k")
        self.assertIn("[Client Reply]:\nThanks, I will review this.", result.original_text)
        versions = main.get_brief_versions(self.id)
        self.assertEqual(len(versions), 1)
        self.assertNotEqual(self.dump(), before)  # reply persisted without a duplicate version snapshot

    def test_brief_changed_while_gemini_runs_is_rejected(self):
        text = "Actually, make it 40k."
        candidate = said("budget", "40k", text, relation="replaces")

        def extraction(_text, _existing):
            self.edit("budget", "45k")
            return [candidate], "gemini"

        with patch.object(main, "extract_items_from_text", side_effect=extraction):
            with self.assertRaises(HTTPException) as ctx:
                main.merge_client_reply(self.id, ClientReplyRequest(reply_text=text))
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(self.item("budget").value, "45k")
        self.assertEqual(len(main.get_brief_versions(self.id)), 2)
        self.assertNotIn("[Client Reply]:", main._load_brief(self.id).original_text)

    def test_dismissing_requirement_preserves_item_evidence_and_history(self):
        item = self.item("budget")
        before_evidence = list(item.evidence)
        result = main.dismiss_requirement(self.id, item.id)
        dismissed = next(i for i in result.items if i.id == item.id)
        self.assertTrue(dismissed.dismissed)
        self.assertEqual(dismissed.value, item.value)
        self.assertEqual(dismissed.evidence, before_evidence)
        self.assertFalse(any(q.related_item_category == "budget" for q in result.questions))
        version = main.get_brief_versions(self.id)[0]
        self.assertEqual(version["changes"][0]["field"], "dismissed")
        self.assertEqual((version["changes"][0]["old"], version["changes"][0]["new"]), (0, 1))

    def test_dismissed_missing_item_is_not_an_open_question_and_can_be_reactivated(self):
        item = self.item("definition_of_done")
        result = main.dismiss_requirement(self.id, item.id)
        self.assertTrue(next(i for i in result.items if i.id == item.id).dismissed)
        self.assertFalse(any(q.related_item_category == "definition_of_done" for q in result.questions))
        result = main.update_item(self.id, item.id, UpdateItemRequest(value="Works on mobile"))
        active = next(i for i in result.items if i.id == item.id)
        self.assertFalse(active.dismissed)
        self.assertEqual(active.label.value, "DRAFT")

    def test_reopening_dismissed_requirement_without_editing_value(self):
        item = self.item("budget")
        main.dismiss_requirement(self.id, item.id)
        result = main.update_item(self.id, item.id, UpdateItemRequest(value=item.value))
        active = next(i for i in result.items if i.id == item.id)
        self.assertFalse(active.dismissed)
        self.assertEqual(len(main.get_brief_versions(self.id)), 3)

    def test_requirement_deletion_preserves_full_record_and_evidence_in_version(self):
        item = self.item("budget")
        prior_versions = len(main.get_brief_versions(self.id))
        response = main.delete_requirement(self.id, item.id)
        self.assertEqual(response, {"deleted": True, "id": item.id, "brief_id": self.id})
        self.assertFalse(any(i.id == item.id for i in main._load_brief(self.id).items))
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM evidence WHERE item_id=?", (item.id,)).fetchone()[0], 0)
        versions = main.get_brief_versions(self.id)
        self.assertEqual(len(versions), prior_versions + 1)
        change = versions[0]["changes"][0]
        self.assertEqual(change["field"], "deleted")
        self.assertEqual(change["old"]["value"], item.value)
        self.assertEqual([(e["quote"], e["relation"]) for e in change["old"]["evidence"]],
                         [(e["quote"], e["relation"]) for e in item.evidence])

    def test_whole_brief_deletion_is_scoped_and_cascades_related_rows(self):
        other_text = "Other brief requirement is 20k."
        with patch.object(main, "extract_items_from_text",
                          return_value=([said("budget", "20k", other_text)], "gemini")):
            other_id = main.create_brief(CreateBriefRequest(original_text=other_text)).id
        other_item = self.item("budget", main._load_brief(other_id))
        self.assertTrue(main.delete_brief(self.id)["deleted"])
        with self.assertRaises(HTTPException):
            main._load_brief(self.id)
        self.assertEqual(main._load_brief(other_id).id, other_id)
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM items WHERE request_id=?", (self.id,)).fetchone()[0], 0)
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM items WHERE request_id=?", (other_id,)).fetchone()[0], 0)
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM evidence WHERE item_id=?", (other_item.id,)).fetchone()[0], 0)
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM versions WHERE request_id=?", (other_id,)).fetchone()[0], 0)

    def test_long_accumulated_noop_reply_is_preserved_in_version_history(self):
        with sqlite3.connect(self.path) as conn:
            conn.execute("UPDATE requests SET original_text=? WHERE id=?", ("x" * 4990, self.id))
        reply = "Thanks, I will review this."
        with patch.object(main, "extract_items_from_text", return_value=([], "gemini")):
            result = main.merge_client_reply(self.id, ClientReplyRequest(reply_text=reply))
        self.assertEqual(result.reply_outcome, "no_change")
        self.assertEqual(result.reply_audit_location, "version_history")
        self.assertEqual(len(result.original_text), 4990)
        version = main.get_brief_versions(self.id)[0]
        self.assertEqual(version["client_reply"], reply)
        self.assertEqual(version["changes"], [])

    def test_long_accumulated_changed_reply_is_preserved_in_change_history(self):
        with sqlite3.connect(self.path) as conn:
            conn.execute("UPDATE requests SET original_text=? WHERE id=?", ("x" * 4990, self.id))
        reply = "Actually, make it 40k."
        with patch.object(main, "extract_items_from_text",
                          return_value=([said("budget", "40k", reply, relation="replaces")], "gemini")):
            result = main.merge_client_reply(self.id, ClientReplyRequest(reply_text=reply))
        self.assertEqual((result.reply_outcome, result.reply_audit_location), ("updated", "version_history"))
        self.assertEqual(len(result.original_text), 4990)
        version = main.get_brief_versions(self.id)[0]
        self.assertEqual(version["client_reply"], reply)
        self.assertEqual(self.item("budget").value, "40k")

    def test_two_concurrent_replies_only_one_applies_to_the_same_snapshot(self):
        barrier = threading.Barrier(2)

        def extraction(text, _existing):
            barrier.wait(timeout=5)
            amount = "40k" if "40k" in text else "30k"
            return [said("budget", amount, text, relation="replaces")], "gemini"

        def run(text):
            try:
                return main.merge_client_reply(self.id, ClientReplyRequest(reply_text=text))
            except HTTPException as exc:
                return exc

        with patch.object(main, "extract_items_from_text", side_effect=extraction):
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(run, ("Actually, make it 40k.", "Actually, make it 30k.")))
        self.assertEqual(sum(isinstance(result, HTTPException) and result.status_code == 409
                             for result in results), 1)
        self.assertEqual(sum(not isinstance(result, HTTPException) and result.reply_outcome == "updated"
                             for result in results), 1)
        self.assertIn(self.item("budget").value, {"40k", "30k"})
        self.assertEqual(len(main.get_brief_versions(self.id)), 2)

    def test_conflict_is_pending_not_overwritten_then_resolved(self):
        result = self.reply("We can spend 40k.", said("budget", "40k", "We can spend 40k."))
        self.assertEqual(result.reply_outcome, "updated")
        item = self.item("budget")
        self.assertEqual((item.value, item.pending_value, item.label.value, item.needs_clarification),
                         ("50k", "40k", "DRAFT", True))
        result = self.reply("Yes, 40k is right.", said("budget", "40k", "Yes, 40k is right."))
        self.assertEqual(result.reply_outcome, "updated")
        self.assertEqual((self.item("budget").value, self.item("budget").pending_value), ("40k", None))

    def test_vague_or_unquoted_reply_does_not_confirm(self):
        self.reply("Maybe 30k.", said("budget", "30k", "Maybe 30k.", relation="replaces"),
                   said("launch_date", "May", "never said"))
        self.assertEqual(self.item("budget").value, "50k")
        self.assertEqual(self.item("launch_date").label.value, "MISSING")

    def test_generic_approval_does_not_confirm(self):
        self.edit("definition_of_done", "Works on mobile")
        target = self.item("definition_of_done")
        self.reply("Yes, sounds good.", said("definition_of_done", "ok", "Yes, sounds good.",
                                             target_id=target.id, relation="agrees"))
        self.assertEqual(self.item("definition_of_done").label.value, "DRAFT")
        self.reply("Yes, mobile is correct.", said("definition_of_done", "mobile", "Yes, mobile is correct.",
                                                   target_id=target.id, relation="agrees"))
        self.assertEqual(self.item("definition_of_done").label.value, "CONFIRMED")

    def test_client_statement_does_not_overwrite_manual_value(self):
        self.edit("budget", "45k")
        self.reply("We can spend 60k.", said("budget", "60k", "We can spend 60k."))
        item = self.item("budget")
        self.assertEqual((item.value, item.pending_value, item.label.value), ("45k", "60k", "DRAFT"))

    def criteria(self):
        for value in ("Works on mobile", "Load time 3 seconds"):
            main.add_item(self.id, AddItemRequest(category="definition_of_done", value=value))
        return self.done()

    def done(self):
        return [(i.id, i.value, i.label.value) for i in main._load_brief(self.id).items
                if i.category == "definition_of_done"]

    def test_yes_sounds_good_with_same_value_confirms_nothing(self):
        self.edit("budget", "45k")
        for relation in ("states", "agrees"):
            self.reply("Yes, sounds good.", said("budget", "45k", "Yes, sounds good.",
                                                 target_id=self.item("budget").id, relation=relation))
        self.assertEqual(self.item("budget").label.value, "DRAFT")

    def test_okay_with_multiple_requirements_changes_nothing(self):
        before = self.criteria()
        self.reply("Okay", said("definition_of_done", "Works on mobile", "Okay"))
        self.assertEqual(self.done(), before)

    def test_ambiguous_reply_without_valid_target_touches_no_row(self):
        before = self.criteria()
        text = "Actually, make it 5 seconds."
        brief = self.reply(text, said("definition_of_done", "5 seconds", text,
                                      target_id=9999, relation="replaces"))
        self.assertEqual(self.done()[:2], before)
        new = [i for i in brief.items if i.category == "definition_of_done"][2]
        self.assertEqual((new.label.value, new.needs_clarification, new.source_quote), ("DRAFT", True, text))

    def test_explicit_approval_confirms_only_that_requirement(self):
        self.criteria()
        text = "Yes, it must work on mobile."
        self.reply(text, said("definition_of_done", "Works on mobile", text))
        self.assertEqual([r[2] for r in self.done()], ["CONFIRMED", "DRAFT"])

    def test_clear_replacement_of_one_criterion(self):
        before = self.criteria()
        text = "Actually, make the load time 5 seconds instead."
        self.reply(text, said("definition_of_done", "Load time 5 seconds", text,
                              target_id=before[1][0], relation="replaces"))
        self.assertEqual(self.done(), [before[0], (before[1][0], "Load time 5 seconds", "CONFIRMED")])
        old = [c["old"] for c in main.get_brief_versions(self.id)[0]["changes"] if c["field"] == "value"]
        self.assertEqual(old, ["Load time 3 seconds"])

    def _brief_with_owners_and_deadline(self, owners=("Client will provide the text.",)):
        text = " ".join((*owners, "Launch date is 15 January 2027."))
        extracted = [said("content_owner", owner, owner) for owner in owners]
        extracted.append(said("launch_date", "15 January 2027", "Launch date is 15 January 2027."))
        with patch.object(main, "extract_items_from_text", return_value=(extracted, "gemini")):
            brief = main.create_brief(CreateBriefRequest(original_text=text))
        return brief

    def test_explicit_replacement_combines_fragments_and_targets_content_owner(self):
        brief = self._brief_with_owners_and_deadline()
        content = next(i for i in brief.items if i.category == "content_owner")
        launch = next(i for i in brief.items if i.category == "launch_date")
        text = ("To confirm, I will provide the logo by 10 February 2027, and your team will write "
                "all website content. This replaces the previous arrangement.")
        self.reply_to(
            brief.id,
            text,
            said("content_owner", "I will provide the logo", text, target_id=content.id, relation="replaces"),
            said("content_owner", "Your team will write all website content", text, target_id=content.id),
            said("launch_date", "10 February 2027", "I will provide the logo by 10 February 2027."),
        )
        after = main._load_brief(brief.id)
        content_after = next(i for i in after.items if i.id == content.id)
        launch_after = next(i for i in after.items if i.id == launch.id)
        self.assertEqual(content_after.value,
                         "I will provide the logo; Your team will write all website content")
        self.assertEqual((content_after.label.value, content_after.source_quote), ("CONFIRMED", text))
        self.assertEqual(launch_after.value, "15 January 2027")
        self.assertEqual(launch_after.label.value, "CONFIRMED")
        self.assertEqual(len([i for i in after.items if i.category == "content_owner"]), 1)

    def test_exact_explicit_replacement_handles_live_fragment_shape_through_api_merge(self):
        old_quote = "Client will provide the logo and written content."
        brief = self._brief_with_owners_and_deadline(owners=(old_quote,))
        content = next(i for i in brief.items if i.category == "content_owner")
        launch = next(i for i in brief.items if i.category == "launch_date")
        reply = ("This replaces the previous arrangement: I will provide the logo by 10 February 2027, "
                 "and your team will write all website content.")
        expected = "We will provide the logo by 10 February 2027; your team will write all website content."

        # Gemini can return sentence-level claims without attaching the final replacement
        # sentence or relation to either claim. Exercise that shape through the API merge.
        result = self.reply_to(
            brief.id, reply,
            said("content_owner", "We will provide the logo by 10 February 2027",
                 "Correction: We will provide the logo by 10 February 2027."),
            said("content_owner", "your team will write all website content.",
                 "Your team will write all website content."),
            said("launch_date", "10 February 2027", "We will provide the logo by 10 February 2027"),
        )

        updated = next(i for i in result.items if i.id == content.id)
        unchanged_launch = next(i for i in result.items if i.id == launch.id)
        self.assertEqual((updated.value, updated.label.value, updated.pending_value,
                          updated.needs_clarification, updated.source_quote),
                         (expected, "CONFIRMED", None, False, reply))
        self.assertEqual((unchanged_launch.value, unchanged_launch.label.value),
                         ("15 January 2027", "CONFIRMED"))
        self.assertEqual(len([i for i in result.items if i.category == "content_owner"]), 1)
        self.assertIn({"quote": old_quote, "relation": "superseded"}, updated.evidence)
        versions = main.get_brief_versions(brief.id)
        self.assertEqual(versions[0]["client_reply"], reply)
        value_change = next(change for change in versions[0]["changes"] if change["field"] == "value")
        self.assertEqual((value_change["old"], value_change["new"], value_change["old_quote"]),
                         (old_quote, expected, old_quote))
        conn = sqlite3.connect(self.path)
        original_snapshot_json = conn.execute(
            "SELECT brief_snapshot_json FROM versions WHERE id=?", (versions[1]["id"],)
        ).fetchone()[0]
        conn.close()
        original_snapshot = json.loads(original_snapshot_json)
        self.assertEqual(next(row for row in original_snapshot if row["id"] == content.id)["value"], old_quote)

    def test_ambiguous_explicit_replacement_stays_draft(self):
        brief = self._brief_with_owners_and_deadline()
        content = next(i for i in brief.items if i.category == "content_owner")
        text = "This replaces the previous arrangement; maybe the team can handle content."
        result = self.reply_to(brief.id, text, said("content_owner", "Team can handle content", text,
                                       target_id=content.id, relation="replaces", unclear=True))
        item = next(i for i in result.items if i.id == content.id)
        self.assertEqual((item.value, item.pending_value, item.label.value, item.needs_clarification),
                         ("Client will provide the text.", "Team can handle content", "DRAFT", True))
        self.assertTrue(item.question)

    def test_conflicting_explicit_replacement_stays_draft(self):
        brief = self._brief_with_owners_and_deadline()
        content = next(i for i in brief.items if i.category == "content_owner")
        text = ("This replaces the previous arrangement: we will provide the logo by 10 February 2027 "
                "or 15 February 2027.")
        result = self.reply_to(
            brief.id, text,
            said("content_owner", "We will provide the logo by 10 February 2027", text,
                 target_id=content.id, relation="replaces", unclear=True,
                 conflict_quote="15 February 2027"),
        )
        item = next(i for i in result.items if i.id == content.id)
        self.assertEqual((item.value, item.pending_value, item.label.value, item.needs_clarification),
                         ("Client will provide the text.",
                          "We will provide the logo by 10 February 2027", "DRAFT", True))
        self.assertEqual(item.conflict_quote, text)

    def test_partial_replacement_changes_only_targeted_requirement(self):
        brief = self._brief_with_owners_and_deadline(
            owners=("Client will provide the text.", "Client will provide the photos."))
        content_items = [i for i in brief.items if i.category == "content_owner"]
        launch = next(i for i in brief.items if i.category == "launch_date")
        text = "The client will provide photos instead. This replaces the previous arrangement."
        result = self.reply_to(brief.id, text, said("content_owner", "Client will provide photos", text,
                                       target_id=content_items[1].id, relation="replaces"))
        self.assertEqual([(i.id, i.value) for i in result.items if i.category == "content_owner"],
                         [(content_items[0].id, "Client will provide the text."),
                          (content_items[1].id, "Client will provide photos")])
        self.assertEqual(next(i for i in result.items if i.id == launch.id).value, "15 January 2027")
        self.assertEqual(len([i for i in result.items if i.category == "content_owner"]), 2)

    def test_replacement_preserves_pending_history_and_all_quotes(self):
        brief = self._brief_with_owners_and_deadline()
        content = next(i for i in brief.items if i.category == "content_owner")
        pending_quote = "We could maybe send the draft text next week."
        self.reply_to(brief.id, pending_quote,
                      said("content_owner", "Send the draft text next week", pending_quote,
                                       target_id=content.id, unclear=True))
        before_replace = main._load_brief(brief.id)
        old_pending = next(i for i in before_replace.items if i.id == content.id).pending_value
        replacement = "The team will write all website content instead."
        result = self.reply_to(brief.id, replacement,
                               said("content_owner", "The team will write all website content",
                                              replacement, target_id=content.id, relation="replaces"))
        final = next(i for i in result.items if i.id == content.id)
        self.assertEqual((final.value, final.label.value),
                         ("The team will write all website content", "CONFIRMED"))
        self.assertIn({"quote": "Client will provide the text.", "relation": "superseded"}, final.evidence)
        self.assertIn({"quote": pending_quote, "relation": "conflicts"}, final.evidence)
        self.assertIn({"quote": replacement, "relation": "supports"}, final.evidence)
        versions = main.get_brief_versions(brief.id)
        self.assertEqual(len(versions), 3)
        conn = sqlite3.connect(self.path)
        pending_snapshot_json = conn.execute(
            "SELECT brief_snapshot_json FROM versions WHERE id=?", (versions[1]["id"],)
        ).fetchone()[0]
        conn.close()
        pending_snapshot = json.loads(pending_snapshot_json)
        self.assertEqual(next(row for row in pending_snapshot if row["id"] == content.id)["pending_value"],
                         old_pending)
        self.assertEqual(versions[1]["client_reply"], pending_quote)
        self.assertEqual(versions[1]["changes"][0]["quote"], pending_quote)

    def test_multiple_criteria(self):
        for value in ("Works on mobile", "Loads fast"):
            main.add_item(self.id, AddItemRequest(category="definition_of_done", value=value))
        rows = [i for i in main._load_brief(self.id).items if i.category == "definition_of_done"]
        self.assertEqual([i.label.value for i in rows], ["DRAFT", "DRAFT"])

    def test_gemini_failure_changes_nothing(self):
        before = self.dump()
        with patch.dict("os.environ", {"GEMINI_API_KEY": "fake"}), \
             patch.dict(sys.modules, fake_sdk()):
            with self.assertRaises(HTTPException) as ctx:
                main.merge_client_reply(self.id, ClientReplyRequest(reply_text="Make it 1k."))
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(self.dump(), before)

    def test_no_demo_fallback_on_merge(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            with self.assertRaises(ExtractionError):
                extractor.extract_items_from_text("hi", [])

    def test_old_database_is_not_migrated_on_startup(self):
        c = sqlite3.connect(self.path)
        c.execute("PRAGMA user_version = 0")
        c.close()
        before = self.path.read_bytes()
        with self.assertRaises(RuntimeError):
            database.init_db()
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
