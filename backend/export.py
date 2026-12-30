"""Markdown export. All client and user text is escaped or fenced."""
import re

TRACKED = ("pages_and_features", "definition_of_done")
FIELDS = {"value": "Value", "label": "Status", "source_quote": "Client quote",
          "conflict_quote": "Conflicting quote", "pending_value": "Pending value", "delivery_status": "Delivery",
          "deleted": "Deleted requirement"}
SOURCES = {"manual": "manual edit", "client_reply": "client reply", "migration": "migration"}
ORIGIN = {"client": "Client statement", "manual": "Manually proposed (not client-approved)",
          "unverified": "Unverified extraction", "none": "No information yet"}
DELIVERY = {"done": "Delivered", "not_started": "Not Started"}


def esc(text):
    text = " ".join(str(text).split())
    text = re.sub(r"([\\`*_\[\]<>#|~&])", r"\\\1", text)
    return re.sub(r"^([-+=]|\d+(?=[.)]))", lambda m: "\\" + m[1] if not m[1].isdigit() else m[1] + "\\", text)


def fenced(text):
    fence = "`" * max([3] + [len(run) + 1 for run in re.findall(r"`+", text)])
    return [f"{fence}text", text, fence]


def name(category):
    return esc(category.replace("_", " ").capitalize())


def shown(field, value):
    if value is None:
        return "(none)"
    return DELIVERY.get(value, value) if field == "delivery_status" else esc(value)


def checkbox(item):
    mark = "x" if item.delivery_status == "done" else " "
    return f"- [{mark}] {esc(item.value)} (#{item.id}; requirement: {item.label.value}; delivery: {DELIVERY[item.delivery_status]})"


def to_markdown(brief, versions):
    out = [f"# BriefReady: Brief #{brief.id}", "", f"Created: {brief.created_at}", "",
           "## Original client message", "", *fenced(brief.original_text), "", "## Requirements", ""]
    for i in brief.items:
        out += [f"### {name(i.category)} (#{i.id})", "",
                f"- Status: **{i.label.value}**", f"- Value: {esc(i.value)}", f"- Source: {ORIGIN[i.source]}"]
        if i.needs_clarification:
            out.append("- Needs clarification: yes")
        if i.pending_value:
            out.append(f"- Pending conflicting value: {esc(i.pending_value)}")
        if i.category in TRACKED and i.label.value != "MISSING":
            out.append(f"- Delivery: {DELIVERY[i.delivery_status]}")
        quotes = [(e["relation"], e["quote"]) for e in i.evidence]
        known = {q for _, q in quotes}
        for relation, quote in (("supports" if i.source == "client" else "related", i.source_quote),
                                ("conflicts", i.conflict_quote)):
            if quote and quote not in known:
                quotes.append((relation, quote))
        out += [f"- Client quote ({relation}): “{esc(quote)}”" for relation, quote in quotes]
        out.append("")

    live = [i for i in brief.items if i.label.value != "MISSING"]
    for title, category in (("Definition of Done", "definition_of_done"), ("Deliverables checklist", "pages_and_features")):
        rows = [checkbox(i) for i in live if i.category == category]
        out += [f"## {title}", "", *(rows or ["Nothing recorded yet."]), ""]

    out += ["## Clarification questions", ""]
    out += [f"{n}. {esc(q.text)}" for n, q in enumerate(brief.questions, 1)] or ["No open questions."]
    out += ["", "## Version history", ""]
    for v in reversed(versions):
        out += [f"### {v['created_at']}: {esc(v['changes_summary'])}", ""]
        if v["client_reply"]:
            out += ["Client reply:", "", *fenced(v["client_reply"]), ""]
        changes = v["changes"]
        if changes is None:
            out.append("No field-level changes were recorded for this entry.")
        for c in changes or []:
            if c["field"] in FIELDS:
                if c["field"] == "deleted":
                    deleted = c["old"]
                    out.append(f"- Deleted requirement #{c['item_id']}: {esc(deleted['value'])} "
                               f"(previous status: {deleted['label']}; source: {ORIGIN.get(deleted['source'], deleted['source'])})")
                    for evidence in deleted.get("evidence", []):
                        out.append(f"  - Preserved evidence ({esc(evidence['relation'])}): “{esc(evidence['quote'])}”")
                    continue
                out.append(f"- {name(c['category'])} #{c['item_id']}, {FIELDS[c['field']]}: "
                           f"{shown(c['field'], c['old'])} → {shown(c['field'], c['new'])} "
                           f"({SOURCES.get(c['source'], c['source'])})")
                if c.get("old_quote") and c["field"] == "value":
                    out.append(f"  - Previous client quote: “{esc(c['old_quote'])}”")
        if changes == []:
            out.append("Initial requirements recorded; there are no earlier values." if v["changes_summary"] == "Initial draft"
                       else "No requirement values changed.")
        out.append("")
    return "\n".join(out)
