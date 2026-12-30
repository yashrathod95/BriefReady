import re
from typing import List, Tuple
from .schemas import BriefItem, BriefQuestion, Label


# The checklist can be expanded as new requirements are identified.
GAP_CHECKLIST = [
    {
        "category": "pages_and_features",
        "title": "Pages and features",
        "priority": 1,
        "default_question": "Which exact pages or features do you need in the first version?",
    },
    {
        "category": "launch_date",
        "title": "Launch date / Deadline",
        "priority": 1,
        "default_question": "What exact date does the site need to be live?",
    },
    {
        "category": "content_owner",
        "title": "Content and photos",
        "priority": 2,
        "default_question": "Who will send the text, prices, and photos, and by when?",
    },
    {
        "category": "definition_of_done",
        "title": "Definition of done",
        "priority": 2,
        "default_question": "What must work for you to consider this project finished?",
    },
    {
        "category": "visual_style",
        "title": "Visual style",
        "priority": 3,
        "default_question": "Which two websites have a look and feel that matches what you want?",
    },
]

# Vague words that force an DRAFT label even if quoted
VAGUE_TERMS = {
    "modern",
    "simple",
    "clean",
    "nice",
    "soon",
    "quickly",
    "asap",
    "urgent",
    "fast",
    "before the festival",
    "professional",
    "sleek",
    "maybe",
    "might",
    "probably",
    "possibly",
    "perhaps",
    "if possible",
    "not sure",
}


def _normalize(text: str) -> str:
    """Lowercase and collapse whitespace for reliable substring matching."""
    return re.sub(r"\s+", " ", text.strip().lower())


def quote_exists_in_message(quote: str | None, original_text: str) -> bool:
    """Checks whether the LLM's quote actually appears in the original client message."""
    if not quote or not quote.strip():
        return False
    return _normalize(quote) in _normalize(original_text)


def contains_vague_term(text: str | None) -> bool:
    """Detects subjective or open-ended terms."""
    if not text:
        return False
    norm = _normalize(text)
    return any(
        (term in norm) if " " in term else re.search(rf"\b{re.escape(term)}\b", norm) is not None
        for term in VAGUE_TERMS
    )


def apply_deterministic_rules(
    original_text: str, extracted_items: List[BriefItem]
) -> Tuple[List[BriefItem], List[BriefQuestion], List[str]]:
    """
    Runs all non-LLM verification rules on extracted items:
    1. Quote verification -> no match downgrades CONFIRMED to DRAFT.
    2. Vague term detection -> downgrades CONFIRMED to DRAFT.
    3. Conflict detection -> two disagreeing quotes force DRAFT.
    4. Gap checklist -> unmentioned topics are added as MISSING ("To be confirmed").
    5. Prioritized questions & confirmed-only deliverables list.
    """
    verified_items: List[BriefItem] = []
    seen_categories = set()

    for item in extracted_items:
        cat_key = item.category.strip().lower()
        seen_categories.add(cat_key)

        has_valid_quote = quote_exists_in_message(item.source_quote, original_text)

        # Rule 1: Two statements disagree -> DRAFT with both quotes shown
        if item.conflict_quote and quote_exists_in_message(item.conflict_quote, original_text):
            item.label = Label.DRAFT
            if not item.question:
                item.question = f"You mentioned conflicting details for {item.category}. Which one should we follow?"

        # Rule 2: No matching quote -> cannot stay CONFIRMED
        elif item.label == Label.CONFIRMED and not has_valid_quote:
            item.label = Label.DRAFT
            item.source_quote = None
            if not item.question:
                item.question = f"Can you confirm the exact details for {item.category}?"

        # Rule 3: Vague wording -> force DRAFT
        elif item.label == Label.CONFIRMED and contains_vague_term(item.source_quote):
            item.label = Label.DRAFT
            if not item.question:
                item.question = f"You mentioned '{item.source_quote}'—can you be more specific?"

        verified_items.append(item)

    # Rule 4: Inject missing checklist topics as "To be confirmed"
    priority_map = {entry["category"].strip().lower(): entry["priority"] for entry in GAP_CHECKLIST}
    for entry in GAP_CHECKLIST:
        if entry["category"] not in seen_categories:
            verified_items.append(
                BriefItem(
                    category=entry["category"],
                    value="To be confirmed",
                    label=Label.MISSING,
                    source_quote=None,
                    question=entry["default_question"],
                )
            )

    # Rule 5: Build prioritized questions list (highest impact first)
    questions: List[BriefQuestion] = []
    for item in verified_items:
        if item.label in (Label.DRAFT, Label.MISSING) and item.question:
            questions.append(
                BriefQuestion(
                    text=item.question,
                    related_item_category=item.category,
                    priority=priority_map.get(item.category.lower(), 3),
                )
            )
    questions.sort(key=lambda q: q.priority)

    # Deliverables checklist contains CONFIRMED items only
    deliverables = [
        f"{item.category}: {item.value}"
        for item in verified_items
        if item.label == Label.CONFIRMED
    ]

    return verified_items, questions, deliverables
