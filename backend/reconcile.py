"""Apply manual edits and client replies to requirements one row at a time."""
import json
import re
from datetime import datetime, timezone

from .export import TRACKED
from .rules import contains_vague_term, quote_exists_in_message
from .schemas import BriefItem, Label

PLACEHOLDER = "To be confirmed"
REPLACE = r"\b(actually|instead|rather than|no longer|changed?|replaced?|make (it|that)|moved?|push(ed)? (it )?to)\b"
EXPLICIT_REPLACEMENT = r"\b(?:this|that|it)\s+replaces?\s+(?:the\s+)?(?:previous|prior|old)\s+(?:arrangement|agreement|plan)\b|\b(?:previous|prior|old)\s+(?:arrangement|agreement|plan)\s+(?:is|are)\s+no\s+longer\s+valid\b|\b(?:instead|rather than)\b"
ADD = r"\b(also|add|additionally|as well|in addition|plus)\b"
AGREE = r"\b(yes|agreed?|approved?|confirmed?|correct|that works|is fine|go ahead)\b"
HEDGE = r"\b(but|except|unless|if)\b|\?"
# Words that never identify a particular requirement.
GENERIC = set("yes yeah yep ok okay sounds good great fine thanks thank you sure agreed agree approved approve "
              "correct confirmed confirm right that this it is are be the an to of on in and or for we me my our "
              "all looks look perfect cool go ahead works work please so do does with will should must website "
              "project page pages actually instead make".split())
NEGATE = r"\b(not|no|don't|cannot|can't)\b"


def _norm(text):
    return " ".join((text or "").lower().split()).strip(" .")


def _tokens(text):
    words = re.findall(r"[a-z0-9]+", _norm(text).replace("_", " "))
    return {w for w in words if (len(w) > 1 or w.isdigit()) and w not in GENERIC}


def _grounded(quote, value):
    """True when the client's own words contain at least half of the value's specific words."""
    wanted = _tokens(value)
    return bool(wanted) and len(wanted & _tokens(quote)) * 2 >= len(wanted)


def _now():
    return datetime.now(timezone.utc).isoformat()


def to_brief_item(raw):
    status = Label.CONFIRMED if raw.source_quote and not raw.unclear else Label.DRAFT
    return BriefItem(category=raw.category.strip().lower(), value=raw.value.strip()[:500], label=status,
                     source_quote=raw.source_quote, conflict_quote=raw.conflict_quote,
                     question=raw.question)


def _evidence(conn, item_id, quote, relation):
    if not quote:
        return
    cur = conn.execute("UPDATE evidence SET relation=? WHERE item_id=? AND quote=?", (relation, item_id, quote))
    if not cur.rowcount:
        conn.execute("INSERT INTO evidence (item_id, quote, relation, recorded_at) VALUES (?,?,?,?)",
                     (item_id, quote, relation, _now()))


def record_version(conn, request_id, summary, changes, reply=None):
    snapshot = [dict(r) for r in conn.execute("SELECT * FROM items WHERE request_id=? ORDER BY id", (request_id,))]
    conn.execute(
        "INSERT INTO versions (request_id, brief_snapshot_json, client_reply, changes_summary, created_at, changes_json) "
        "VALUES (?,?,?,?,?,?)", (request_id, json.dumps(snapshot), reply, summary, _now(), json.dumps(changes)))


def _insert(conn, request_id, **fields):
    fields["request_id"] = request_id
    cur = conn.execute(f"INSERT INTO items ({', '.join(fields)}) VALUES ({', '.join('?' * len(fields))})",
                       tuple(fields.values()))
    return cur.lastrowid


def _update(conn, row, origin, changes, **fields):
    """Write only real differences and describe each one for history."""
    diff = {k: v for k, v in fields.items() if row[k] != v}
    if not diff:
        return
    if "value" in diff and row["delivery_status"] == "done":
        diff["delivery_status"] = "not_started"  # changed work has not been delivered
    conn.execute(f"UPDATE items SET {', '.join(k + '=?' for k in diff)} WHERE id=?", (*diff.values(), row["id"]))
    for key, value in diff.items():
        changes.append({"item_id": row["id"], "category": row["category"], "field": key,
                        "old": row[key], "new": value, "source": origin})


def manual_edit(conn, request_id, item_id, value):
    row = conn.execute("SELECT * FROM items WHERE id=? AND request_id=?", (item_id, request_id)).fetchone()
    if not row:
        return False
    value = value.strip() or PLACEHOLDER
    if value == row["value"]:
        if row["dismissed"]:
            changes = []
            _update(conn, row, "manual", changes, dismissed=0)
            record_version(conn, request_id, f"Requirement reopened: {row['category']}", changes)
        return True
    empty, changes = value == PLACEHOLDER, []
    _evidence(conn, item_id, row["source_quote"], "superseded")
    _update(conn, row, "manual", changes, value=value, label="MISSING" if empty else "DRAFT",
            source="none" if empty else "manual", source_quote=None, conflict_quote=None,
            pending_value=None, needs_clarification=0, edited_by_user=1, dismissed=0)
    record_version(conn, request_id, f"Manual edit: {row['category']}", changes)
    return True


def set_delivery(conn, request_id, item_id, status):
    row = conn.execute("SELECT * FROM items WHERE id=? AND request_id=?", (item_id, request_id)).fetchone()
    if not row:
        return False
    if row["category"] not in TRACKED or row["label"] == "MISSING" or row["dismissed"]:
        raise ValueError("Delivery is tracked only for recorded pages, features and acceptance criteria.")
    changes = []
    _update(conn, row, "manual", changes, delivery_status=status)
    if changes:
        record_version(conn, request_id, f"Delivery update: {row['category']}", changes)
    return True


def add_manual(conn, request_id, category, value):
    blank = conn.execute("SELECT id FROM items WHERE request_id=? AND category=? AND label='MISSING' AND dismissed=0",
                         (request_id, category)).fetchone()
    if blank:
        manual_edit(conn, request_id, blank["id"], value)
        return
    item_id = _insert(conn, request_id, category=category, value=value, label="DRAFT",
                      source="manual", edited_by_user=1)
    record_version(conn, request_id, f"Manual addition: {category}",
                   [{"item_id": item_id, "category": category, "field": "value",
                     "old": None, "new": value, "source": "manual"}])


def insert_extracted(conn, request_id, item, now):
    status = item.label.value
    quoted = bool(item.source_quote)
    item_id = _insert(
        conn, request_id, category=item.category, value=item.value, label=status,
        source_quote=item.source_quote, conflict_quote=item.conflict_quote, question=item.question,
        source="none" if status == "MISSING" else "client" if quoted else "unverified",
        needs_clarification=int(status == "DRAFT"))
    _evidence(conn, item_id, item.source_quote, "supports")
    _evidence(conn, item_id, item.conflict_quote, "conflicts")


def dismiss_item(conn, request_id, item_id):
    row = conn.execute("SELECT * FROM items WHERE id=? AND request_id=?", (item_id, request_id)).fetchone()
    if not row or row["dismissed"]:
        return False
    changes = []
    _update(conn, row, "manual", changes, dismissed=1)
    record_version(conn, request_id, f"Requirement dismissed: {row['category']}", changes)
    return True


def delete_item(conn, request_id, item_id):
    row = conn.execute("SELECT * FROM items WHERE id=? AND request_id=?", (item_id, request_id)).fetchone()
    if not row:
        return False
    evidence = [dict(e) for e in conn.execute(
        "SELECT quote, relation, recorded_at FROM evidence WHERE item_id=? ORDER BY id", (item_id,))]
    deleted_record = {**dict(row), "evidence": evidence}
    conn.execute("DELETE FROM items WHERE id=? AND request_id=?", (item_id, request_id))
    record_version(conn, request_id, f"Requirement deleted: {row['category']}", [{
        "item_id": item_id, "category": row["category"], "field": "deleted",
        "old": deleted_record, "new": None, "source": "manual",
    }])
    return True


add_manual.insert_extracted = insert_extracted


def _target(rows, raw, category, value, quote, explicit_replacement=False):
    """Return (row, ambiguous). Never guesses between rows."""
    for row in rows:
        if row["id"] == raw.target_id:
            return row, False
    same = [r for r in rows if _norm(r["value"]) == _norm(value)]
    if len(same) == 1:
        return same[0], False
    blank = next((r for r in rows if r["label"] == "MISSING"), None)
    if blank or not rows:
        return blank, False
    if re.search(AGREE, quote, re.I):
        named = [r for r in rows if _grounded(quote, r["value"])]
        if len(named) == 1:
            return named[0], False
    listed = category in ("definition_of_done", "pages_and_features")
    if not listed and len(rows) == 1:
        return rows[0], False
    replacing = explicit_replacement or raw.relation == "replaces" or re.search(REPLACE, quote, re.I)
    adding = category == "definition_of_done" or re.search(ADD, quote, re.I)
    if explicit_replacement and len(rows) == 1:
        return rows[0], False
    return None, bool(replacing or not (listed and adding))


def merge(conn, request_id, reply, raw_items):
    changes = []
    raw_items = list(raw_items)
    # Gemini may return multiple fragments for one replaced requirement (for
    # example, who supplies the logo and who writes the content). Reconcile the
    # category as one replacement so a later fragment cannot erase an earlier one.
    reply_has_explicit_replacement = bool(re.search(EXPLICIT_REPLACEMENT, reply, re.I))
    replacement_categories = {
        raw.category.strip().lower()
        for raw in raw_items
        if ((raw.relation == "replaces" and
             (re.search(EXPLICIT_REPLACEMENT, raw.source_quote or "", re.I)
              or reply_has_explicit_replacement))
            or (raw.category.strip().lower() == "content_owner" and reply_has_explicit_replacement)
            or (raw.category.strip().lower() != "launch_date" and
                re.search(EXPLICIT_REPLACEMENT, raw.source_quote or "", re.I)))
    }
    grouped = []
    consumed = set()
    for index, raw in enumerate(raw_items):
        category_key = raw.category.strip().lower()
        if index in consumed:
            continue
        if category_key in replacement_categories:
            related = [(i, candidate) for i, candidate in enumerate(raw_items)
                       if i not in consumed and candidate.category.strip().lower() == category_key]
            values = list(dict.fromkeys(candidate.value.strip() for _, candidate in related if candidate.value.strip()))
            raw = raw.model_copy(update={
                "value": "; ".join(values)[:500], "source_quote": reply, "relation": "replaces",
                "unclear": any(candidate.unclear for _, candidate in related),
                "conflict_quote": next((candidate.conflict_quote for _, candidate in related
                                         if candidate.conflict_quote), None),
            })
            consumed.update(i for i, _ in related)
        else:
            consumed.add(index)
        grouped.append(raw)

    for raw in grouped:
        quote, value = raw.source_quote, raw.value.strip()[:500]
        if not value or not quote_exists_in_message(quote, reply):
            continue  # no verbatim client evidence, so nothing changes
        category = raw.category.strip().lower()
        if (category == "launch_date"
                and (re.search(EXPLICIT_REPLACEMENT, quote, re.I)
                     or re.search(EXPLICIT_REPLACEMENT, reply, re.I))
                and not re.search(r"\b(launch|go[- ]live|deadline|site online|website online)\b", quote, re.I)):
            continue  # a date attached to another deliverable is not a project launch date
        rows = conn.execute("SELECT * FROM items WHERE request_id=? AND category=? AND dismissed=0 ORDER BY id",
                            (request_id, category)).fetchall()
        if not _tokens(quote):
            continue  # "Yes", "Okay", "Sounds good": approves nothing in particular
        explicit_replacement = bool(
            (re.search(EXPLICIT_REPLACEMENT, quote, re.I)
             or (raw.relation == "replaces" and re.search(EXPLICIT_REPLACEMENT, reply, re.I)))
            and (raw.relation == "replaces" or category != "launch_date")
        )
        row, ambiguous = _target(rows, raw, category, value, quote, explicit_replacement)
        firm = not (raw.unclear or raw.conflict_quote or contains_vague_term(quote)
                    or re.search(HEDGE, quote, re.I))
        clear = firm and _grounded(quote, value)
        status = "CONFIRMED" if clear and not ambiguous else "DRAFT"
        confirmed = dict(label="CONFIRMED", source="client", source_quote=quote, conflict_quote=None,
                         pending_value=None, needs_clarification=0)
        if row is None and (raw.relation == "agrees" or (re.search(AGREE, quote, re.I) and rows)):
            continue  # an approval we cannot tie to one requirement
        if row is None:
            question = (f"Which requirement does '{quote}' change, or is it new?"[:500]
                        if ambiguous else raw.question)
            item_id = _insert(conn, request_id, category=category, value=value, label=status,
                              source="client", source_quote=quote, question=question,
                              needs_clarification=int(status == "DRAFT"))
            _evidence(conn, item_id, quote, "supports")
            changes.append({"item_id": item_id, "category": category, "field": "value",
                            "old": None, "new": value, "source": "client_reply", "quote": quote})
            continue

        negated = bool(re.search(NEGATE, quote, re.I)) and not re.search(NEGATE, row["value"], re.I)
        only = len(rows) == 1
        named = (_grounded(quote, row["value"])
                 and not any(_grounded(quote, o["value"]) for o in rows if o["id"] != row["id"])
                 ) or (only and _tokens(category) <= _tokens(quote))
        agrees = firm and named and not negated and bool(re.search(AGREE, quote, re.I)) and (
            _norm(value) == _norm(row["value"]) or raw.relation == "agrees")
        same = _norm(value) == _norm(row["value"])
        start = len(changes)
        if raw.relation == "agrees" and not agrees and not same:
            relation = "related"
        elif row["label"] == "MISSING":
            _update(conn, row, "client_reply", changes, value=value, **{
                **confirmed, "label": status, "needs_clarification": int(not clear)})
            relation = "supports"
        elif agrees:
            _evidence(conn, row["id"], row["source_quote"], "related")
            _update(conn, row, "client_reply", changes, **confirmed)
            relation = "supports"
        elif same and not negated:
            if clear and named:
                _evidence(conn, row["id"], row["source_quote"], "related")
                _update(conn, row, "client_reply", changes, **confirmed)
            relation = "supports" if clear and named else "related"
        elif clear and not negated and (
            (raw.relation == "replaces" and re.search(REPLACE, quote, re.I))
            or explicit_replacement
            or (row["pending_value"] and _norm(value) == _norm(row["pending_value"]) and re.search(AGREE, quote, re.I))
            or (row["label"] == "DRAFT" and not row["pending_value"] and row["needs_clarification"]
                and row["source"] != "manual" and not row["conflict_quote"])
        ):
            _evidence(conn, row["id"], row["source_quote"], "superseded")
            _update(conn, row, "client_reply", changes, value=value, **confirmed)
            relation = "supports"
        else:  # conflicting: keep the current value
            question = (f"Please confirm whether '{row['value']}' still applies." if same else
                        f"Should {category.replace('_', ' ')} be '{row['value']}' or '{value}'?")[:500]
            _update(conn, row, "client_reply", changes, label="DRAFT", pending_value=None if same else value,
                    conflict_quote=quote, needs_clarification=1, question=question)
            relation = "conflicts"
        _evidence(conn, row["id"], quote, relation)
        for change in changes[start:]:
            change["quote"] = quote
            change["old_quote"] = row["source_quote"]
    changed = bool(changes)
    if changed:
        record_version(conn, request_id, "Merged client reply", changes, reply)
    return changed
