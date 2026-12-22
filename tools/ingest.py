#!/usr/bin/env python3
"""Ingest a question source into the item bank: validate -> dedupe -> merge -> write.

The bank (`content/item-bank.json`) is what `tools/build_arena.py` consumes. Today it is the
projection of the flashcards master; this script is how it grows to thousands of items without
losing control of what is in it:

  source.json/.jsonl  ->  shape check  ->  field check  ->  dedupe  ->  bank (master + ingested)

Rules, in the order they matter:

  * **Nothing invalid is written.** Every problem is collected and printed with the item and the
    field that caused it, the exit code is 1, and the output file is left untouched.
  * **Nothing is truncated to fit.** A bank whose pool would exceed the size ceiling is refused,
    never trimmed: cutting questions is how an item bank rots.
  * **Duplicates are dropped and reported**: same question and same options (whitespace and case
    do not hide one). The same item with a *different* answer is a conflict and fails the run --
    silently keeping either of the two would teach the wrong answer half the time.
  * **The master prefix is untouched.** Ingested items are appended after the master projection and
    declared in `_meta.ingested`, so `tools/check_item_bank.py` still proves bank <-> master and
    bank <-> page.

Usage:

  # add a source to the bank (rebuilds: master projection + the sources given here)
  python tools/ingest.py --source content/sources/demo-import.json

  # add another source without losing the ones already declared in the bank
  python tools/ingest.py --source content/sources/more.json --append

  # prove the committed bank is what these sources produce (exit 1 = drift)
  python tools/ingest.py --source content/sources/demo-import.json --check

  # rebuild the master part from the flashcards checkout too
  python tools/ingest.py --deck ../ccar-f --source content/sources/demo-import.json
"""
import argparse
import hashlib
import json
import os
import sys
import unicodedata

import item_bank

ROOT = item_bank.ROOT
LETTERS = item_bank.LETTERS
DOMAINS = item_bank.DOMAINS
ITEM_KEYS = item_bank.ITEM_KEYS
GENERATOR = "tools/ingest.py"

# Field names a source may use, and the bank field each one fills.
ALIASES = {
    "q": "question",
    "s": "scenario",
    "why": "why_correct_es",
    "explanation": "why_correct_es",
    "rationale": "why_correct_es",
    "answer": "correct",
    "answers": "correct",
    "domain_id": "domain",
    "options_text": "options",
}
KNOWN_KEYS = set(ITEM_KEYS) | set(ALIASES) | {"item_type"}

# The page is one static file: this is the point where the pool stops being a page and starts being
# a download. Measured, not guessed -- see content/README.md ("Adding content at scale").
SCALE_CEILING_PAGE_BYTES = 4_000_000
PLACEHOLDER_PAGE = os.path.join(ROOT, "demo/ccarf-arena-demo.html")


class IngestError(ValueError):
    """A source that cannot be read, or a run that must be refused."""


class Raw:
    """One entry of a source, with the label used in every message about it."""

    __slots__ = ("where", "data")

    def __init__(self, where, data):
        self.where = where
        self.data = data

    def __repr__(self):
        return "Raw(%r)" % self.where


class Result:
    """What a run produced: the bank (or None), the report, and the lines to print."""

    def __init__(self):
        self.code = 0
        self.bank = None
        self.errors = []
        self.lines = []
        self.report = {"sources": [], "bank": {}}

    def report_text(self):
        return "\n".join(self.lines)

    def print(self):
        if self.lines:
            print(self.report_text())


# --- reading a source -------------------------------------------------------

def label(path):
    """How a path is named in messages: repo-relative inside the repo, base name outside."""
    try:
        relative = os.path.relpath(os.path.abspath(path), ROOT)
    except ValueError:              # another drive; not our problem here
        return os.path.basename(path)
    return os.path.basename(path) if relative.startswith("..") else relative


def sha256_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def load_source(path):
    """Read a source file into Raw entries. `.json` (list, {'items'}, {'cards'}) or `.jsonl`."""
    if not os.path.exists(path):
        raise IngestError("no such source: %s" % path)
    extension = os.path.splitext(path)[1].lower()
    if extension not in (".json", ".jsonl"):
        raise IngestError("source %s: unknown format %r — use .json (a list, or {\"items\": [...]}) "
                          "or .jsonl (one item per line)" % (label(path), extension or "(none)"))
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    name = label(path)
    entries = []
    if extension == ".jsonl":
        for number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                entries.append(Raw("%s line %d" % (name, number), json.loads(line)))
            except ValueError as error:
                raise IngestError("%s line %d: not valid JSON (%s)" % (name, number, error))
    else:
        try:
            doc = json.loads(text)
        except ValueError as error:
            raise IngestError("%s: not valid JSON (%s)" % (name, error))
        if isinstance(doc, dict):
            for key in ("items", "cards"):
                if isinstance(doc.get(key), list):
                    doc = doc[key]
                    break
            else:
                raise IngestError("%s: no 'items' (or 'cards') list in the object" % name)
        if not isinstance(doc, list):
            raise IngestError("%s: expected a list of items, found %s" % (name, type(doc).__name__))
        entries = [Raw("%s item %d" % (name, index), entry) for index, entry in enumerate(doc)]
    if not entries:
        raise IngestError("%s: no items — an empty source adds nothing; remove it or fill it"
                          % name)
    return entries


# --- validating one item ----------------------------------------------------

def _norm(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def ignored_keys(raw):
    """Keys the bank has no field for: reported, never copied, never silently trusted."""
    return sorted(key for key in raw if key not in KNOWN_KEYS)


def _text(raw, field, where, required=True):
    value = raw.get(field)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError("%s: %r is empty or missing" % (where, field))
        return ""
    if not isinstance(value, str):
        raise ValueError("%s: %r is a %s, not a string" % (where, field, type(value).__name__))
    return value.strip()


def _domain(value, where):
    original = value
    if isinstance(value, bool):
        raise ValueError("%s: domain is a boolean" % where)
    if isinstance(value, int):
        number = value
    elif isinstance(value, str):
        text = value.strip().upper()
        if text.startswith("D"):
            text = text[1:]
        if not text.isdigit():
            raise ValueError("%s: domain %r is not a number — a domain is 1-5 (or 'D1'..'D5')"
                             % (where, original))
        number = int(text)
    else:
        raise ValueError("%s: domain is a %s, not a number" % (where, type(value).__name__))
    if number not in DOMAINS:
        raise ValueError("%s: domain %r is not one of 1-5" % (where, original))
    return number


def _options(value, where):
    if isinstance(value, dict):
        mapped = {}
        for key, text in value.items():
            letter = str(key).strip().upper()
            mapped[letter] = text
        if set(mapped) != set(LETTERS):
            raise ValueError("%s: options carry %d letter(s) (%s) — a duel needs exactly four, A-D"
                             % (where, len(mapped), ", ".join(sorted(mapped)) or "none"))
    elif isinstance(value, (list, tuple)):
        if len(value) != 4:
            raise ValueError("%s: options hold %d entries — a duel needs exactly four, A-D"
                             % (where, len(value)))
        mapped = dict(zip(LETTERS, value))
    else:
        raise ValueError("%s: options is a %s — expected four A-D (object or list)"
                         % (where, type(value).__name__))
    out = {}
    for letter in LETTERS:
        text = mapped[letter]
        if not isinstance(text, str):
            raise ValueError("%s: option %s is a %s, not a string"
                             % (where, letter, type(text).__name__))
        if not text.strip():
            raise ValueError("%s: option %s is empty" % (where, letter))
        out[letter] = text.strip()
    seen = {}
    for letter, text in out.items():
        key = _norm(text)
        if key in seen:
            raise ValueError("%s: options %s and %s are the same text — a duel needs one right "
                             "answer among four different ones" % (where, seen[key], letter))
        seen[key] = letter
    return out


def _correct(value, where):
    if isinstance(value, bool):
        raise ValueError("%s: correct is a boolean — use A-D or a 0-based index 0-3" % where)
    if isinstance(value, int):
        if not 0 <= value <= 3:
            raise ValueError("%s: correct is the index %d — a 0-based index must be 0-3 (or the "
                             "letter A-D)" % (where, value))
        return LETTERS[value]
    if isinstance(value, str):
        text = value.strip()
        if text.upper() in LETTERS:
            return text.upper()
        if text.isdigit() and 0 <= int(text) <= 3:
            return LETTERS[int(text)]
        raise ValueError("%s: correct is %r — must be A-D or a 0-based index 0-3"
                         % (where, value))
    raise ValueError("%s: correct is a %s — must be A-D or a 0-based index 0-3"
                     % (where, type(value).__name__))


def normalize(raw, where="item"):
    """One source entry -> one bank item, or a ValueError that names where and what is wrong."""
    if not isinstance(raw, dict):
        raise ValueError("%s: expected an object, found %s" % (where, type(raw).__name__))
    if raw.get("item_type", "single") != "single":
        raise ValueError("%s: item_type %r cannot be served — a duel is four options with one "
                         "answer" % (where, raw.get("item_type")))

    merged = {}
    for key, value in raw.items():
        field = ALIASES.get(key, key)
        if field not in ITEM_KEYS:
            continue
        if field in merged and merged[field] != value:
            raise ValueError("%s: %r and %r disagree — give the field once"
                             % (where, field, key))
        merged[field] = value

    ident = merged.get("id")
    if not isinstance(ident, str) or not ident.strip():
        raise ValueError("%s: id is missing — every item needs a stable id" % where)
    ident = ident.strip()
    if any(character in ident for character in "\n\r\t"):
        raise ValueError("%s: id %r carries whitespace" % (where, ident))

    return {
        "id": ident,
        "domain": _domain(merged.get("domain"), where),
        "subdomain": _text(merged, "subdomain", where, required=False),
        "scenario": _text(merged, "scenario", where),
        "question": _text(merged, "question", where),
        "options": _options(merged.get("options"), where),
        "correct": _correct(merged.get("correct"), where),
        "why_correct_es": _text(merged, "why_correct_es", where),
    }


def fingerprint(item):
    """Identity of an item: its question and its four options, ignoring case and spacing."""
    payload = "\x1f".join([_norm(item["question"])]
                          + [_norm(item["options"][letter]) for letter in LETTERS])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def question_key(item):
    return _norm(item["question"])


# --- the run ----------------------------------------------------------------

def _master_of(bank):
    return item_bank.master_part(bank)


def _declared_sources(bank):
    return list(bank.get("_meta", {}).get("ingested") or [])


def _resolve(recorded):
    path = recorded
    if not os.path.isabs(path):
        path = os.path.join(ROOT, path)
    return path


def _record_path(path):
    """How a source is remembered in the bank: repo-relative when it lives in the repo."""
    absolute = os.path.abspath(path)
    relative = os.path.relpath(absolute, ROOT)
    return path if relative.startswith("..") else relative


def run(sources=(), base_path=None, out_path=None, deck=None, append=False, write=False,
        dry_run=False, check=False, max_pool_bytes=None, report_path=None):
    """Validate, dedupe and merge; write the bank when asked. Returns a Result."""
    result = Result()
    base_path = base_path or item_bank.BANK_PATH
    out_path = out_path or base_path
    max_pool_bytes = item_bank.MAX_POOL_BYTES if max_pool_bytes is None else max_pool_bytes

    # 1) the master part of the bank: from the deck when given, else from the bank on disk
    try:
        if deck:
            base_bank = item_bank.bank_from_deck(deck)
        else:
            base_bank = item_bank.load_bank(base_path)
    except (item_bank.BankError, ValueError, OSError) as error:
        result.errors.append("base bank: %s" % error)
        result.code = 1
        result.lines.append("ingest: FAIL — the bank to grow is unusable; nothing was written")
        result.lines.extend("  " + error for error in result.errors)
        return result

    master = _master_of(base_bank)
    known_ids = {item["id"]: "the bank" for item in master}
    known_fp = {fingerprint(item): item for item in master}
    questions = {}
    for item in master:
        questions.setdefault(question_key(item), []).append(item["id"])

    # 2) which sources this run covers: the declared ones (when appending) plus the given ones
    wanted = []
    if append:
        for record in _declared_sources(base_bank):
            path = _resolve(record["source"])
            if not os.path.exists(path):
                result.errors.append(
                    "%s (declared by the bank, %d items) is gone — restore it, or run without "
                    "--append so its items are dropped on purpose"
                    % (record["source"], int(record.get("items", 0))))
            wanted.append(path)
    wanted.extend(sources)
    if result.errors:
        result.code = 1
        result.lines.append("ingest: FAIL — %d problem(s); nothing was written" % len(result.errors))
        result.lines.extend("  " + error for error in result.errors)
        return result

    # 3) read, validate, dedupe
    ingested, entries = [], []
    for path in wanted:
        entry = {"source": _record_path(path), "sha256": "", "read": 0, "items": 0,
                 "dropped_duplicates": 0, "dropped": [], "near": [], "ignored_keys": {}}
        try:
            raw_items = load_source(path)
            entry["sha256"] = sha256_file(path)
        except IngestError as error:
            result.errors.append(str(error))
            continue
        entry["read"] = len(raw_items)
        for raw in raw_items:
            where = raw.where
            ident = raw.data.get("id") if isinstance(raw.data, dict) else None
            if isinstance(ident, str) and ident.strip():
                where = "%s (%s)" % (raw.where, ident.strip())
            try:
                candidate = normalize(raw.data, where)
            except ValueError as error:
                result.errors.append(str(error))
                continue
            for key in ignored_keys(raw.data):
                entry["ignored_keys"].setdefault(key, 0)
                entry["ignored_keys"][key] += 1

            stamp = fingerprint(candidate)
            previous = known_fp.get(stamp)
            if previous is not None:
                if previous["correct"] != candidate["correct"]:
                    result.errors.append(
                        "%s: duplicates %r but answers %r where it answers %r — the same question "
                        "and options cannot have two answers; fix the source, nothing was written"
                        % (raw.where, previous["id"], candidate["correct"], previous["correct"]))
                else:
                    reason = ("already in the bank as %r" % previous["id"]
                              if known_ids.get(previous["id"]) == "the bank"
                              else "duplicate of %r in this run" % previous["id"])
                    if previous["why_correct_es"] != candidate["why_correct_es"]:
                        reason += " (the explanations differ; kept the first)"
                    entry["dropped_duplicates"] += 1
                    entry["dropped"].append({"where": raw.where, "id": candidate["id"],
                                             "duplicate_of": previous["id"], "reason": reason})
                continue
            if candidate["id"] in known_ids:
                result.errors.append(
                    "%s: two different items share the id %r (%s) — ids identify an item; renumber "
                    "one" % (raw.where, candidate["id"], known_ids[candidate["id"]]))
                continue

            twins = questions.get(question_key(candidate))
            if twins:
                entry["near"].append({"ids": [twins[0], candidate["id"]],
                                      "question": candidate["question"][:80]})

            known_fp[stamp] = candidate
            known_ids[candidate["id"]] = raw.where
            questions.setdefault(question_key(candidate), []).append(candidate["id"])
            entry["items"] += 1
            ingested.append(candidate)
        entries.append(entry)

    result.report["sources"] = entries
    if result.errors:
        result.code = 1
        result.lines.append("ingest: FAIL — %d problem(s) in %d source(s); nothing was written"
                            % (len(result.errors), len(entries)))
        result.lines.extend("  " + error for error in result.errors)
        return result

    # 4) the bank: the master projection, then the ingested items in source order
    items = list(master) + ingested
    meta = {key: value for key, value in base_bank["_meta"].items() if key != "ingested"}
    meta["items"] = len(items)
    if entries:
        meta["generator"] = GENERATOR
        meta["ingested"] = entries
    bank = {"_meta": meta, "items": items}

    try:
        pool_bytes = len(item_bank.pool_json(item_bank.pool_from_bank(bank)).encode("utf-8"))
    except (item_bank.BankError, ValueError) as error:
        result.errors.append("the merged bank is not servable: %s" % error)
        result.code = 1
        result.lines.append("ingest: FAIL — the merged bank is not servable; nothing was written")
        result.lines.extend("  " + error for error in result.errors)
        return result

    page_bytes = _projected_page_bytes(pool_bytes)
    if pool_bytes > max_pool_bytes:
        result.errors.append(
            "the pool would be %s bytes (ceiling %s) — the page would be about %.1f MB. Nothing was "
            "truncated: raise --max-pool-bytes deliberately, reduce item_bank.BUDGET, or split the "
            "bank. (%d items)" % (_thousands(pool_bytes), _thousands(max_pool_bytes),
                                  (page_bytes or pool_bytes) / 1e6, len(items)))
        result.code = 1
        result.lines.append("ingest: FAIL — the bank would make the page too heavy; nothing was "
                            "written")
        result.lines.extend("  " + error for error in result.errors)
        return result
    if page_bytes and page_bytes > SCALE_CEILING_PAGE_BYTES:
        result.errors.append("the page would be %.1f MB, over the %.1f MB this pipeline accepts"
                             % (page_bytes / 1e6, SCALE_CEILING_PAGE_BYTES / 1e6))
        result.code = 1
        result.lines.append("ingest: FAIL — the page would be too heavy; nothing was written")
        result.lines.extend("  " + error for error in result.errors)
        return result

    # 5) report
    for entry in entries:
        result.lines.append("ingest: %s — %d read, %d new, %d duplicate(s) dropped"
                            % (entry["source"], entry["read"], entry["items"],
                               entry["dropped_duplicates"]))
        for drop in entry["dropped"]:
            result.lines.append("ingest:   dropped %s (%s): %s"
                                % (drop["where"], drop["id"], drop["reason"]))
        for near in entry["near"]:
            result.lines.append("ingest:   near: %s and %s ask the same question with different "
                                "options (both kept)" % tuple(near["ids"]))
        for key, times in sorted(entry["ignored_keys"].items()):
            result.lines.append("ingest:   %d item(s) carry %r, which the bank does not use"
                                % (times, key))
    if entries:
        result.lines.append("ingest: bank %d items (%d master + %d ingested), pool %s KB, page "
                            "~%s KB" % (len(items), len(master), len(ingested),
                                        _thousands(pool_bytes // 1024),
                                        _thousands((page_bytes or pool_bytes) // 1024)))
    result.report["bank"] = {"path": _record_path(out_path), "items": len(items),
                             "master_items": len(master), "ingested_items": len(ingested),
                             "pool_bytes": pool_bytes, "page_bytes": page_bytes}

    text = item_bank.dump_bank(bank)
    result.bank = bank
    if check:
        current = ""
        if os.path.exists(out_path):
            with open(out_path, encoding="utf-8") as fh:
                current = fh.read()
        if current != text:
            result.code = 1
            result.lines.append("ingest: DRIFT — %s is not what these sources produce; run it "
                                "without --check" % _record_path(out_path))
        else:
            result.lines.append("ingest: %s is what these sources produce (%d items)"
                                % (_record_path(out_path), len(items)))
        return result

    if write and not dry_run:
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(text)
        result.lines.append("ingest: wrote %s — %d items" % (_record_path(out_path), len(items)))
    else:
        result.lines.append("ingest: dry run — %s would be %d items"
                            % (_record_path(out_path), len(items)))

    if report_path:
        result.report["sources"] = entries
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(result.report, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
        result.lines.append("ingest: report -> %s" % _record_path(report_path))
    return result


def _thousands(number):
    return "{:,}".format(int(number))


def _projected_page_bytes(pool_bytes):
    """What the page would weigh: today's page, minus today's pool, plus the new pool."""
    try:
        with open(PLACEHOLDER_PAGE, encoding="utf-8") as fh:
            html = fh.read()
    except OSError:
        return None
    import re
    found = re.search(r"^const POOL = (\[.*\]);$", html, re.M)
    if not found:
        return None
    return len(html) - len(found.group(1).encode("utf-8")) + pool_bytes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", action="append", default=[],
                        help="question source (.json or .jsonl); repeat for several")
    parser.add_argument("--base", default=item_bank.BANK_PATH,
                        help="bank to grow (default: content/item-bank.json)")
    parser.add_argument("--out", default=None, help="bank to write (default: the base)")
    parser.add_argument("--deck", default=os.environ.get("CCARF_DECK"),
                        help="flashcards checkout: rebuild the master part from cards/cards.json")
    parser.add_argument("--append", action="store_true",
                        help="keep the sources the bank already declares and add these")
    parser.add_argument("--check", action="store_true",
                        help="do not write; exit 1 when the file on disk is not what this produces")
    parser.add_argument("--dry-run", action="store_true", help="validate and report, write nothing")
    parser.add_argument("--report", default=None, help="write a JSON report here")
    parser.add_argument("--max-pool-bytes", type=int, default=item_bank.MAX_POOL_BYTES,
                        help="refuse a bank whose pool would exceed this (default: %(default)s)")
    args = parser.parse_args(argv)

    try:
        result = run(sources=args.source, base_path=args.base, out_path=args.out or args.base,
                     deck=args.deck, append=args.append, write=not (args.check or args.dry_run),
                     dry_run=args.dry_run, check=args.check,
                     max_pool_bytes=args.max_pool_bytes, report_path=args.report)
    except (item_bank.BankError, IngestError, ValueError, OSError) as error:
        print("ingest: FAIL — %s" % error)
        return 1
    result.print()
    return result.code


if __name__ == "__main__":
    sys.exit(main())
