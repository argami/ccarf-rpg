#!/usr/bin/env python3
"""Fills the duel question pool from the single content source.

The seed template carries `const POOL = /*__ITEM_BANK__*/ null;` — no data, on purpose: the pool is
generated from content/item-bank.json (see content/README.md) so the game cannot hold a second copy
of the item bank. Run tools/sync_item_bank.py when the flashcards master changes.
"""
import item_bank


def apply(out, bank=None):
    assert out.count(item_bank.PLACEHOLDER) == 1, \
        "item_bank: expected exactly one '%s' in the seed" % item_bank.PLACEHOLDER
    bank = bank if bank is not None else item_bank.load_bank()
    pool = item_bank.pool_from_bank(bank)
    print("POOL <- %d items from content/item-bank.json" % len(pool))
    return out.replace(item_bank.PLACEHOLDER,
                       "const POOL = %s;" % item_bank.pool_json(pool), 1)
