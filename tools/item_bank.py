#!/usr/bin/env python3
"""The game's item bank: one source, one projection, no hand-kept copies.

The flashcards master (`cards/cards.json` in argami/ccarflashcards) is the single source of truth.
`content/item-bank.json` is a generated snapshot of the subset this game can serve, and `const POOL`
in the built page is generated from that snapshot on every build. See content/README.md.

This module holds the whole contract in one place so the sync tool, the build and the drift gate
cannot disagree about it:

  project_card()   master card -> bank item      (verbatim text, same field names)
  pool_from_bank() bank item   -> POOL entry     (the six keys the game runs on, clipped to the budget)
  clip()           the display budget: cut on a word boundary, never in the middle of a word
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# $CCARF_BANK lets a build or a test point at another bank (a scale run, a candidate import)
# without touching the committed file.
BANK_PATH = os.environ.get("CCARF_BANK") or os.path.join(ROOT, "content/item-bank.json")

LETTERS = "ABCD"
DOMAINS = (1, 2, 3, 4, 5)
ITEM_KEYS = ("id", "domain", "subdomain", "scenario", "question", "options", "correct",
             "why_correct_es")
META_KEYS = ("source", "source_sha256", "source_items", "items", "projection", "generator")

# The pool is what ships to the browser, so there is a ceiling on it: past this size the page stops
# being a page and becomes a download. tools/ingest.py refuses a bank that would exceed it and never
# trims questions to fit. Measured: 2,301 items at the real items' weight are ~2.1 MB of pool.
MAX_POOL_BYTES = 3_000_000

SOURCE = "argami/ccarflashcards:cards/cards.json"
GENERATOR = "tools/sync_item_bank.py"
PROJECTION = "item_type=single, options A-D, correct in A-D, text verbatim from the master"

# What the page can afford to carry: the pool is about a third of the HTML, so the long fields are
# clipped to the same budget the old hand-made copy used (measured: 300/170/170 characters). The
# question is never clipped: a clipped question is not a question.
BUDGET = {"scenario": 300, "option": 170, "why": 170}
ELLIPSIS = "…"

# The seed template carries this instead of the data; item_bank_patch fills it in.
PLACEHOLDER = "const POOL = /*__ITEM_BANK__*/ null;"


class BankError(ValueError):
    """The vendored item bank is malformed or does not match its own stamp."""


# --- the display budget -----------------------------------------------------

def clip(text, limit):
    """Clip `text` to `limit` characters, on a word boundary, ending in an ellipsis."""
    if len(text) <= limit:
        return text
    head = text[:limit - 1]
    cut = head.rfind(" ")
    if cut < limit * 0.5:            # no usable boundary (a long token): cut where the budget ends
        cut = len(head)
    return head[:cut].rstrip() + ELLIPSIS


def is_projection_of(shown, full):
    """True when the page shows a prefix of the bank's text (i.e. clipped, not rewritten)."""
    if shown == full:
        return True
    return shown.endswith(ELLIPSIS) and full.startswith(shown[:-1]) and len(shown) < len(full)


# --- master -> bank ---------------------------------------------------------

def is_servable(card):
    """Can the game serve this master card? Duels are four-option, single-answer questions."""
    if card.get("item_type", "single") != "single":
        return False
    options = card.get("options") or {}
    return set(options) == set(LETTERS) and card.get("correct") in LETTERS


def project_card(card):
    """The bank item for one master card: same field names, text verbatim, nothing invented."""
    return {
        "id": card["id"],
        "domain": card["domain"],
        "subdomain": card["subdomain"],
        "scenario": card["scenario"],
        "question": card["question"],
        "options": {letter: card["options"][letter] for letter in LETTERS},
        "correct": card["correct"],
        "why_correct_es": card["why_correct_es"],
    }


def sha256_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def bank_from_deck(deck_dir):
    """Build the bank from the flashcards master: `<deck>/cards/cards.json`."""
    cards_path = os.path.join(deck_dir, "cards/cards.json")
    with open(cards_path, encoding="utf-8") as fh:
        cards = json.load(fh)
    served = [project_card(card) for card in cards if is_servable(card)]
    bank = {
        "_meta": {
            "source": SOURCE,
            "source_sha256": sha256_file(cards_path),
            "source_items": len(cards),
            "items": len(served),
            "projection": PROJECTION,
            "generator": GENERATOR,
        },
        "items": served,
    }
    validate_bank(bank, cards_path)
    return bank


# --- bank on disk -----------------------------------------------------------

def dump_bank(bank):
    """Deterministic serialisation: one item per line, so a re-sync diffs item by item."""
    meta = json.dumps(bank["_meta"], ensure_ascii=False, indent=1, sort_keys=True)
    body = ",\n".join("    " + json.dumps(item, ensure_ascii=False, sort_keys=True)
                      for item in bank["items"])
    return ('{\n  "_meta": ' + meta.replace("\n", "\n  ") + ',\n  "items": [\n'
            + body + "\n  ]\n}\n")


def validate_bank(bank, path=BANK_PATH):
    def fail(message):
        raise BankError("%s: %s" % (os.path.relpath(path, ROOT), message))

    if not isinstance(bank, dict) or set(bank) != {"_meta", "items"}:
        fail("expected an object with exactly '_meta' and 'items'")
    meta, items = bank["_meta"], bank["items"]
    for key in META_KEYS:
        if key not in meta:
            fail("_meta lacks '%s'" % key)
    if not isinstance(items, list) or not items:
        fail("'items' is empty or not a list")
    if meta["items"] != len(items):
        fail("_meta says %r items, the file holds %d — regenerate with %s"
             % (meta["items"], len(items), GENERATOR))
    ingested = meta.get("ingested") or []
    if not isinstance(ingested, list):
        fail("_meta.ingested is not a list")
    declared = 0
    for record in ingested:
        if not isinstance(record, dict) or "source" not in record or "items" not in record:
            fail("_meta.ingested entry without 'source' and 'items': %r" % (record,))
        declared += int(record["items"])
    master_items = len(items) - declared
    if master_items < 0:
        fail("_meta.ingested declares %d items but the file holds %d" % (declared, len(items)))
    if meta["source_items"] < master_items:
        fail("_meta says the master holds %r items, fewer than the %d it projects"
             % (meta["source_items"], master_items))
    if len(str(meta["source_sha256"])) != 64:
        fail("_meta.source_sha256 is not a sha256 of the master")
    seen = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict) or set(item) != set(ITEM_KEYS):
            fail("item %d does not carry exactly %s" % (index, ", ".join(ITEM_KEYS)))
        if item["id"] in seen:
            fail("duplicate id %r" % item["id"])
        seen.add(item["id"])
        if item["domain"] not in DOMAINS:
            fail("%s: domain %r is not 1-5" % (item["id"], item["domain"]))
        if list(item["options"]) != list(LETTERS):
            fail("%s: options are not A-D in order" % item["id"])
        if item["correct"] not in LETTERS:
            fail("%s: correct %r is not A-D" % (item["id"], item["correct"]))
        for field in ("scenario", "question", "why_correct_es"):
            if not isinstance(item[field], str) or not item[field].strip():
                fail("%s: %s is empty" % (item["id"], field))
        for letter, text in item["options"].items():
            if not isinstance(text, str) or not text.strip():
                fail("%s: option %s is empty" % (item["id"], letter))


def load_bank(path=BANK_PATH):
    if not os.path.exists(path):
        raise BankError("%s is missing — regenerate it with %s --deck <ccar-f>"
                        % (os.path.relpath(path, ROOT), GENERATOR))
    with open(path, encoding="utf-8") as fh:
        bank = json.load(fh)
    validate_bank(bank, path)
    return bank


def ingested_count(bank):
    """How many items the bank appends after the master projection (declared in _meta.ingested)."""
    return sum(int(record.get("items", 0)) for record in (bank["_meta"].get("ingested") or []))


def master_part(bank):
    """The items the flashcards master projects: the prefix ingestion never touches."""
    return bank["items"][:len(bank["items"]) - ingested_count(bank)]


# --- bank -> page -----------------------------------------------------------

def pool_from_bank(bank):
    """The `const POOL` list, in bank order, with the display budget applied."""
    validate_bank(bank)
    pool = []
    for item in bank["items"]:
        pool.append({
            "d": str(item["domain"]),
            "s": clip(item["scenario"], BUDGET["scenario"]),
            "q": item["question"],
            "o": [clip(item["options"][letter], BUDGET["option"]) for letter in LETTERS],
            "c": LETTERS.index(item["correct"]),
            "w": clip(item["why_correct_es"], BUDGET["why"]),
        })
    return pool


def pool_json(pool):
    return json.dumps(pool, ensure_ascii=False, separators=(",", ":"))
