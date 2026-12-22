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

`sync_item_bank.py` writes the **master-only** bank and refuses to run when the file on disk declares
ingested sources: what it would drop is `tools/ingest.py`'s, so that tool is the one that rebuilds
both halves (see below).

`check_item_bank.py` looks for the master in `--deck`, then in `$CCARF_DECK`, and skips that half of
the check when neither is given (the publishing job has no second checkout); `--require-deck` turns
the skip into a failure, which is what a content change should be verified with.

## Adding content at scale (`tools/ingest.py`)

The master is one source, not the only one. To take the bank from 301 to thousands of questions, a
source file of new items goes through the pipeline instead of being pasted anywhere:

```
content/sources/<name>.json  ->  tools/ingest.py  ->  content/item-bank.json  ->  const POOL
                                 validate, dedupe     master + declared items     on every build
```

The bank stays *the master projection first, then the ingested items in source order*, and
`_meta.ingested` records each source (path, sha256, items read, items kept, duplicates dropped). So
the drift gate keeps working in both directions: the master prefix must still equal the flashcards
projection, and the page must still equal the bank. The format, the validation rules, the dedupe
semantics and the commands are in `content/sources/README.md`.

Three rules the pipeline does not bend:

- **Invalid content fails with the file, item, id and field named**, and nothing is written.
- **Duplicates are dropped and listed**; the same question and options with a *different answer* is a
  conflict and fails the run. There is no "keep the first, whatever it says".
- **Nothing is truncated to fit.** Past `item_bank.MAX_POOL_BYTES` the run refuses and leaves the
  bank alone.

### Measured impact (2,000 extra questions)

Built for real, not estimated: the flashcards master's 301 items plus 2,000 synthetic items at the
weight of the real ones (`tools/test_ingest.py --emit-scale 2000 /tmp/scale.json`) — the same
scenario/option/explanation lengths, so the pool grows like it would with real content.

| | 301 items | 2,301 items |
|---|---|---|
| pool in the page | 334,264 B (326 KB) | 2,096,554 B (2,047 KB) — 911 B per item |
| `demo/ccarf-arena-demo.html` | 596,282 B (582 KB) | 2,358,572 B (2,303 KB) — **+296 %** |
| the same page, gzip -9 | 197,091 B | 246,891 B — **+25 %** |
| ingest time | — | < 1 s for 2,000 items |

The page grows by the pool and by nothing else. The gzip figure is optimistic here because the
synthetic items share long prefixes; real questions from a model or a human compress less, so plan
on the raw figure for transfer size and the gzip one as the floor.

`item_bank.MAX_POOL_BYTES = 3,000,000` (~3,000 questions at today's text weight) is the ceiling the
pipeline enforces; the build itself has no limit, so the ceiling is what keeps "add content" from
turning the game into a download. At 2,301 questions the page is already 2.3 MB raw, which is the
honest argument for revisiting the display budget (`item_bank.BUDGET`, 300/170/170 characters) or
splitting the bank per domain *before* going further, not after.

Reproduce it:

```bash
S=/tmp/ccarf-scale
mise exec python@3.14.6 -- python tools/test_ingest.py --emit-scale 2000 $S/scale-2000.json
mise exec python@3.14.6 -- python tools/ingest.py --source $S/scale-2000.json --out $S/bank-2000.json
mise exec python@3.14.6 -- python tools/build_arena.py --bank $S/bank-2000.json --out $S/page-2000.html
```

`build_arena.py --bank/--out` and `$CCARF_BANK` exist for exactly this: measure a bigger bank without
touching the committed page or the committed bank.

The game was then driven against that page (`tools/probe.py --source demo` with the 2,301-question
page in place): a creature opened a duel, the question shown was an ingested one, the answer was
accepted and the creature died with the reward paid — the pool is not just bigger, it is served.
