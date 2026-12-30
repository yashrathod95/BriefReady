"""Live Gemini create + merge on a throwaway database. Run: python -m backend.smoke_gemini"""
import os
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    os.environ["BRIEFREADY_DB"] = str(Path(tmp) / "smoke.db")
    from backend import database, main  # loads backend/.env
    from backend.schemas import ClientReplyRequest, CreateBriefRequest

    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("NOT RUN: set GEMINI_API_KEY in backend/.env first.")
    database.init_db()
    brief = main.create_brief(CreateBriefRequest(original_text=(
        "We need a menu page and a contact page. The budget is 50000 rupees. "
        "We prefer a modern minimalist design.")))
    merged = main.merge_client_reply(brief.id, ClientReplyRequest(
        reply_text="Actually, make the budget 40000 rupees instead."))
    for label, result in (("CREATE", brief), ("MERGE", merged)):
        print(label, result.extraction_mode)
        for i in result.items:
            print(f"  {i.id} {i.category}: {i.label.value} | {i.value} | pending: {i.pending_value}")
    ok = any("40" in i.value and i.label.value == "CONFIRMED" for i in merged.items)
    print("PASS" if ok else "CHECK: the replacement did not become CONFIRMED")
    sys.exit(0 if ok else 1)
