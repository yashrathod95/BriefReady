import json
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from .database import get_connection, init_db
from .export import to_markdown
from .extractor import ExtractionError, extract_items_from_text
from .reconcile import add_manual, manual_edit, merge, record_version, set_delivery, to_brief_item
from .rules import GAP_CHECKLIST, apply_deterministic_rules
from .schemas import (
    AddItemRequest,
    BriefItem,
    BriefQuestion,
    BriefResponse,
    ClientReplyRequest,
    CreateBriefRequest,
    DeliveryRequest,
    Label,
    UpdateItemRequest,
)

app = FastAPI(title="BriefReady API", version="1.0.0")

# Allow React/Vite dev server to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def _load_brief(request_id: int) -> BriefResponse:
    with get_connection() as conn:
        req = conn.execute(
            "SELECT * FROM requests WHERE id = ?", (request_id,)
        ).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="Brief not found")

        item_rows = conn.execute(
            "SELECT * FROM items WHERE request_id = ? ORDER BY id", (request_id,)
        ).fetchall()
        evidence = {}
        for e in conn.execute(
            "SELECT e.item_id, e.quote, e.relation FROM evidence e JOIN items i ON i.id = e.item_id "
            "WHERE i.request_id = ? ORDER BY e.id", (request_id,)
        ):
            evidence.setdefault(e["item_id"], []).append({"quote": e["quote"], "relation": e["relation"]})

    items = [BriefItem(**{**dict(r), "evidence": evidence.get(r["id"], [])}) for r in item_rows]
    # Questions are derived from current requirements; old rows in `questions` are kept untouched.
    defaults = {g["category"]: g for g in GAP_CHECKLIST}
    questions = sorted((
        BriefQuestion(
            id=i.id,
            text=i.question or defaults.get(i.category, {}).get("default_question") or f"Please clarify {i.category}.",
            related_item_category=i.category,
            priority=defaults.get(i.category, {}).get("priority", 3),
        )
        for i in items if i.label == Label.MISSING or i.needs_clarification
    ), key=lambda q: q.priority)
    deliverables = [
        f"{item.category}: {item.value}"
        for item in items
        if item.label == Label.CONFIRMED and item.category == "pages_and_features"
    ]

    return BriefResponse(
        id=req["id"],
        original_text=req["original_text"],
        created_at=req["created_at"],
        items=items,
        questions=questions,
        deliverables=deliverables,
    )


@app.get("/")
def health_check():
    return {"status": "ok", "service": "BriefReady API"}


def _extract(text, existing=None):
    try:
        return extract_items_from_text(text, existing)
    except ExtractionError as e:
        raise HTTPException(status_code=503, detail=str(e))


def _require(conn, request_id):
    conn.execute("BEGIN IMMEDIATE")
    req = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
    if not req:
        raise HTTPException(status_code=404, detail="Brief not found")
    return req


@app.post("/briefs", response_model=BriefResponse)
def create_brief(payload: CreateBriefRequest):
    raw, mode = _extract(payload.original_text)
    verified, _questions, _ = apply_deterministic_rules(
        payload.original_text, [to_brief_item(r) for r in raw])
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        request_id = conn.execute(
            "INSERT INTO requests (original_text, created_at) VALUES (?, ?)",
            (payload.original_text, now)).lastrowid
        for item in verified:
            add_manual.insert_extracted(conn, request_id, item, now)
        record_version(conn, request_id, "Initial draft", [])
    brief = _load_brief(request_id)
    brief.extraction_mode = mode
    return brief


@app.patch("/briefs/{request_id}/items/{item_id}", response_model=BriefResponse)
def update_item(request_id: int, item_id: int, payload: UpdateItemRequest):
    with get_connection() as conn:
        _require(conn, request_id)
        if not manual_edit(conn, request_id, item_id, payload.value):
            raise HTTPException(status_code=404, detail="Item not found")
    return _load_brief(request_id)


@app.patch("/briefs/{request_id}/items/{item_id}/delivery", response_model=BriefResponse)
def update_delivery(request_id: int, item_id: int, payload: DeliveryRequest):
    with get_connection() as conn:
        _require(conn, request_id)
        try:
            found = set_delivery(conn, request_id, item_id, payload.delivery_status)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        if not found:
            raise HTTPException(status_code=404, detail="Item not found")
    return _load_brief(request_id)


@app.get("/briefs/{request_id}/export")
def export_brief(request_id: int):
    text = to_markdown(_load_brief(request_id), get_brief_versions(request_id))
    return Response(text, media_type="text/markdown; charset=utf-8")


@app.post("/briefs/{request_id}/items", response_model=BriefResponse)
def add_item(request_id: int, payload: AddItemRequest):
    if not payload.value.strip():
        raise HTTPException(status_code=422, detail="Value cannot be blank")
    with get_connection() as conn:
        _require(conn, request_id)
        add_manual(conn, request_id, payload.category, payload.value.strip())
    return _load_brief(request_id)


@app.post("/briefs/{request_id}/reply", response_model=BriefResponse)
def merge_client_reply(request_id: int, payload: ClientReplyRequest):
    reply = payload.reply_text.strip()
    if not reply:
        raise HTTPException(status_code=422, detail="Reply cannot be blank")
    existing = [{"id": i.id, "category": i.category, "value": i.value}
                for i in _load_brief(request_id).items]
    raw, mode = _extract(reply, existing)  # before any write
    with get_connection() as conn:
        req = _require(conn, request_id)
        merge(conn, request_id, reply, raw)
        conn.execute("UPDATE requests SET original_text = ? WHERE id = ?",
                     (f"{req['original_text']}\n\n[Client Reply]:\n{reply}", request_id))
    brief = _load_brief(request_id)
    brief.extraction_mode = mode
    return brief


@app.get("/briefs")
def list_briefs():
    """Return all saved briefs (newest first) for the history sidebar."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, original_text, created_at FROM requests ORDER BY id DESC"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "preview": r["original_text"][:70] + ("..." if len(r["original_text"]) > 70 else ""),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


@app.get("/briefs/{request_id}")
def get_brief(request_id: int):
    """Load a single brief by ID."""
    return _load_brief(request_id)


@app.get("/briefs/{request_id}/versions")
def get_brief_versions(request_id: int):
    """Return version history snapshots (initial draft, reply merges)."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, client_reply, changes_summary, created_at, changes_json
            FROM versions
            WHERE request_id = ?
            ORDER BY id DESC
            """,
            (request_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "client_reply": r["client_reply"],
            "changes_summary": r["changes_summary"],
            "created_at": r["created_at"],
            "changes": json.loads(r["changes_json"] or "null"),
        }
        for r in rows
    ]


@app.delete("/briefs/{request_id}")
def delete_brief(request_id: int):
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM requests WHERE id = ?", (request_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Brief not found")
    return {"deleted": True, "id": request_id}
