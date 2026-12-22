# The item bank — one source, two derived copies

The game and the flashcards share one bank of exam items. Until now each product carried its own
hand-made copy of it: the flashcards have `cards/cards.json` and the game had a `const POOL` literal
embedded in `demo/ccarf-arena-demo.html.bak`. The two drifted (truncated text, and 38 items whose
question slot showed the scenario again), and nothing noticed. This directory removes the copies.

```
cards/cards.json                     argami/ccarflashcards — the MASTER (347 items, validated there
        │                            against cards/SCHEMA.md and the corpus citations)
        │  tools/sync_item_bank.py   projection: single-response items, four options A–D, verbatim text
        ▼
content/item-bank.json               vendored snapshot committed HERE (301 items) + _meta stamp
        │
        │  tools/build_arena.py → tools/item_bank_patch.py → item_bank.pool_from_bank()
        ▼
demo/ccarf-arena-demo.html           const POOL = [...] — generated on every build
```

## What is authoritative

- **`cards/cards.json` is the master.** It owns ids, subdomains, the multi-response items, the
  rationales, the citations and the deck's own validation (`build/validate_cards.py`). Content work
  happens there and nowhere else.
- **`content/item-bank.json` is a generated snapshot** of the subset the game can serve, with the
  same field names as the master so the comparison is a plain equality check. It is committed
  because publishing runs from this repository alone (`.github/workflows/publish.yml`): a build that
  fetched another repo over the network would let the live site change with no commit here.
  Never edit it by hand — `tools/sync_item_bank.py --deck <path to ccar-f>` writes it, and
  `tools/check_item_bank.py` fails when it does not match the master.
- **`const POOL` in the built HTML is generated.** The seed (`demo/ccarf-arena-demo.html.bak`) carries
  `const POOL = /*__ITEM_BANK__*/ null;` and `item_bank_patch` substitutes the projected bank. A hand
  edit to the built HTML is caught by the gate and disappears on the next build.

## The display budget

The pool is what ships to the browser (roughly a third of the page), so `item_bank.py` clips long
fields exactly as the old hand-made copy did — 300 characters for the scenario, 170 for an option and
for the explanation, cut at the last word boundary and ending in `…`. That budget is the *only*
reason the pool is not byte-identical to the bank, and it lives in one place (`item_bank.BUDGET`).
Questions are never clipped: a clipped question is not a question.

## Commands

```bash
# after the master changed: rewrite the vendored snapshot (needs the flashcards checkout)
mise exec python@3.14.6 -- python tools/sync_item_bank.py --deck ../ccar-f

# the drift gate: bank ↔ master, and bank ↔ the POOL in the built page
mise exec python@3.14.6 -- python tools/check_item_bank.py
CCARF_DECK=../ccar-f mise exec python@3.14.6 -- python tools/check_item_bank.py --require-deck

# the tests behind it
mise exec python@3.14.6 -- python tools/test_item_bank.py
```

`check_item_bank.py` looks for the master in `--deck`, then in `$CCARF_DECK`, and skips that half of
the check when neither is given (the publishing job has no second checkout); `--require-deck` turns
the skip into a failure, which is what a content change should be verified with.
