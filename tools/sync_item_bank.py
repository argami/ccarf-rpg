#!/usr/bin/env python3
"""Rewrite content/item-bank.json from the flashcards master (cards/cards.json).

The bank is a generated file: it is committed here so publishing never needs a second checkout, and
this script is the only thing that should write it. `tools/check_item_bank.py` proves the result and
fails when the two drift, so a content change in the deck without a re-sync is caught, not shipped.

  python tools/sync_item_bank.py --deck ../ccar-f          # write
  python tools/sync_item_bank.py --deck ../ccar-f --check  # only report
"""
import argparse
import json
import os
import sys

import item_bank


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--deck", default=os.environ.get("CCARF_DECK"),
                        help="flashcards checkout holding cards/cards.json (default: $CCARF_DECK)")
    parser.add_argument("--out", default=item_bank.BANK_PATH,
                        help="bank file to write (default: content/item-bank.json)")
    parser.add_argument("--check", action="store_true",
                        help="do not write; fail when the file on disk is not what this would write")
    args = parser.parse_args(argv)

    if not args.deck:
        parser.error("no flashcards checkout: pass --deck or set CCARF_DECK")
    cards_path = os.path.join(args.deck, "cards/cards.json")
    if not os.path.exists(cards_path):
        parser.error("no cards/cards.json under %s" % args.deck)

    try:
        bank = item_bank.bank_from_deck(args.deck)
    except (item_bank.BankError, ValueError, KeyError) as error:
        print("sync: FAIL — the master does not project cleanly: %s" % error)
        return 1
    text = item_bank.dump_bank(bank)

    # This script writes the master-only bank. A bank that declares ingested sources (tools/ingest.py)
    # would lose them here, so refuse instead of overwriting content that came from another pipeline.
    current = ""
    if os.path.exists(args.out):
        with open(args.out, encoding="utf-8") as fh:
            current = fh.read()
    declared = 0
    if current:
        try:
            declared = item_bank.ingested_count(json.loads(current))
        except (ValueError, KeyError):
            declared = 0
    if declared:
        print("sync: REFUSED — %s declares %d ingested item(s) from tools/ingest.py and this script "
              "writes the master-only bank; run tools/ingest.py --deck %s (with its --source flags) "
              "or run it without sources to drop the ingested items on purpose"
              % (os.path.relpath(args.out, item_bank.ROOT), declared, args.deck))
        return 1

    if args.check:
        if current != text:
            print("sync: DRIFT — %s is not what the master projects; run it without --check"
                  % os.path.relpath(args.out, item_bank.ROOT))
            return 1
        print("sync: %s is up to date (%d items)" % (os.path.relpath(args.out, item_bank.ROOT),
                                                     len(bank["items"])))
        return 0

    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    meta = bank["_meta"]
    print("sync: wrote %s — %d items from %d cards (master sha %s…)"
          % (os.path.relpath(args.out, item_bank.ROOT), meta["items"], meta["source_items"],
             meta["source_sha256"][:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
