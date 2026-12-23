#!/usr/bin/env python3
"""The drift gate for the single content source.

Two copies of the item bank exist and neither is allowed to move alone:

  content/item-bank.json  <->  <deck>/cards/cards.json      (the master; needs the flashcards tree)
  const POOL in the page  <->  content/item-bank.json       (always checked; the page is built from it)

Exit code 0 = no drift, 1 = drift or a broken bank, so it works as a gate.

  python tools/check_item_bank.py                     # committed page + bank, master if findable
  CCARF_DECK=../ccar-f python tools/check_item_bank.py --require-deck
  python tools/check_item_bank.py --built site/game.html --deck ../ccar-f
"""
import argparse
import json
import os
import re
import sys

import item_bank

ROOT = item_bank.ROOT
BUILT = os.path.join(ROOT, "demo/ccarf-arena-demo.html")
SEED = BUILT + ".bak"
POOL_RE = re.compile(r"^const POOL = (\[.*\]);$", re.M)
DECK_ENV = "CCARF_DECK"
DECK_NAMES = ("ccar-f", "ccarflashcards")
MAX_FINDINGS = 12
UNSET = object()


def extract_pool(html):
    """The `const POOL` list carried by a page (the seed still carries it as a placeholder)."""
    found = POOL_RE.search(html)
    if not found:
        raise item_bank.BankError("no 'const POOL = [...];' line in the page")
    return json.loads(found.group(1))


def find_deck():
    """Where the flashcards master probably is: $CCARF_DECK, then a sibling checkout.

    An explicitly passed or exported path is returned as-is, even when it is wrong: a master that was
    named and is missing is a failure to report, not a reason to skip the comparison.
    """
    env = os.environ.get(DECK_ENV)
    if env:
        return env
    for base in (ROOT, os.path.dirname(ROOT), os.path.dirname(os.path.dirname(ROOT))):
        for name in DECK_NAMES:
            candidate = os.path.join(base, name)
            if os.path.exists(os.path.join(candidate, "cards/cards.json")):
                return candidate
    return None


def _short(value, width=70):
    if not isinstance(value, str):
        return repr(value)
    return value if len(value) <= width else value[:width - 1] + "…"


def _delta(shown, want):
    """Where two values part company, shown with a little context on each side."""
    if not isinstance(shown, str) or not isinstance(want, str):
        return "page %s | bank %s" % (_short(shown), _short(want))
    if len(shown) < 120 and len(want) < 120:
        return "page %r | bank %r" % (shown, want)
    index = 0
    while index < min(len(shown), len(want)) and shown[index] == want[index]:
        index += 1
    start = max(0, index - 30)
    return "differs at char %d: page …%s… | bank …%s…" % (
        index, shown[start:start + 60], want[start:start + 60])


def compare_pool(pool, bank):
    """Every difference between the page's pool and the projection of the bank."""
    expected = item_bank.pool_from_bank(bank)
    findings = []
    if len(pool) != len(expected):
        findings.append("the page carries %d questions, the bank has %d — rebuild with "
                        "tools/build_arena.py" % (len(pool), len(expected)))
    for index, (shown, want) in enumerate(zip(pool, expected)):
        if not isinstance(shown, dict):
            findings.append("pool[%d] is not an object" % index)
            continue
        for field in ("d", "s", "q", "o", "c", "w"):
            if field not in shown:
                findings.append("pool[%d] has no '%s'" % (index, field))
            elif shown[field] != want[field]:
                findings.append("pool[%d] %s: %s" % (index, field, _delta(shown[field], want[field])))
            if len(findings) >= MAX_FINDINGS:
                return findings
    return findings


def compare_master(bank, deck):
    """Every difference between the vendored bank's master projection and the flashcards master."""
    cards_path = os.path.join(deck, "cards/cards.json")
    if not os.path.exists(cards_path):
        return ["no such file: %s" % cards_path]
    stamp = item_bank.sha256_file(cards_path)
    findings = []
    if stamp != bank["_meta"]["source_sha256"]:
        findings.append("the master changed: content/item-bank.json stamps %s… but %s is %s… — "
                        "run %s --deck %s"
                        % (bank["_meta"]["source_sha256"][:12], _short(cards_path, 40),
                           stamp[:12], item_bank.GENERATOR, deck))
    with open(cards_path, encoding="utf-8") as fh:
        cards = json.load(fh)
    expected = [item_bank.project_card(card) for card in cards if item_bank.is_servable(card)]
    got = item_bank.master_part(bank)
    if len(got) != len(expected):
        findings.append("the bank serves %d master items, the master offers %d — run %s --deck %s "
                        "(ingested items must be declared in _meta.ingested)"
                        % (len(got), len(expected), item_bank.GENERATOR, deck))
    for index, (have, want) in enumerate(zip(got, expected)):
        if have == want:
            continue
        for field in item_bank.ITEM_KEYS:
            if have.get(field) != want.get(field):
                findings.append("item %d (%s) %s: %s"
                                % (index, want["id"], field,
                                   _delta(have.get(field), want.get(field))))
        if len(findings) >= MAX_FINDINGS:
            break
    return findings


def run(built=None, bank_path=None, deck=UNSET, require_deck=False, quiet=False):
    """Check everything that can be checked here. Returns (exit_code, report)."""
    if deck is UNSET:
        deck = find_deck()
    built = built or BUILT
    bank_path = bank_path or item_bank.BANK_PATH
    lines, failed = [], False
    try:
        bank = item_bank.load_bank(bank_path)
    except (item_bank.BankError, ValueError, OSError) as error:
        lines.append("item bank: FAIL — %s" % error)
        report = "\n".join(lines)
        if not quiet:
            print(report)
        return 1, report

    lines.append("item bank %s: %d items, master %s… (%d cards)"
                 % (os.path.relpath(bank_path, ROOT), len(bank["items"]),
                    bank["_meta"]["source_sha256"][:12], bank["_meta"]["source_items"]))

    # 1) the page carries what the bank says
    try:
        with open(built, encoding="utf-8") as fh:
            pool = extract_pool(fh.read())
    except (OSError, item_bank.BankError, ValueError) as error:
        lines.append("page %s: FAIL — %s" % (os.path.relpath(built, ROOT), error))
        failed = True
    else:
        problems = compare_pool(pool, bank)
        if problems:
            failed = True
            lines.append("page %s: DRIFT (%d differences)" % (os.path.relpath(built, ROOT),
                                                              len(problems)))
            lines.extend("  " + problem for problem in problems)
        else:
            lines.append("page %s: %d questions, identical to the bank"
                         % (os.path.relpath(built, ROOT), len(pool)))

    # 2) the bank is the projection of the flashcards master
    if deck:
        problems = compare_master(bank, deck)
        if problems:
            failed = True
            lines.append("master %s: DRIFT (%d differences)" % (_short(deck, 60), len(problems)))
            lines.extend("  " + problem for problem in problems)
        else:
            lines.append("master %s: identical to the bank" % _short(deck, 60))
    else:
        lines.append("master: SKIP — set %s (or --deck) to compare with cards/cards.json"
                     % DECK_ENV)
        if require_deck:
            failed = True
            lines.append("master: FAIL — --require-deck asked for the comparison")

    lines.append("result: %s" % ("DRIFT" if failed else "ok"))
    report = "\n".join(lines)
    if not quiet:
        print(report)
    return (1 if failed else 0), report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--built", help="page to read the pool from (default: the demo build)")
    parser.add_argument("--bank", help="bank file (default: content/item-bank.json)")
    parser.add_argument("--deck", help="flashcards checkout holding cards/cards.json")
    parser.add_argument("--require-deck", action="store_true",
                        help="fail when the master cannot be compared (no checkout, no %s)"
                             % DECK_ENV)
    parser.add_argument("--no-deck", action="store_true", help="do not look for the master")
    args = parser.parse_args(argv)
    deck = None if args.no_deck else (args.deck or find_deck())
    code, _ = run(built=args.built, bank_path=args.bank, deck=deck,
                  require_deck=args.require_deck)
    return code


if __name__ == "__main__":
    sys.exit(main())
