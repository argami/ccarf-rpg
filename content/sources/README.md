# Question sources

A **source** is a file of questions that `tools/ingest.py` validates, deduplicates and appends to
the item bank. The bank is the only thing the build reads; a source is never read at build time.

```
content/sources/<name>.json      questions somebody wrote or generated
        │  tools/ingest.py       validate -> dedupe -> merge after the master projection
        ▼
content/item-bank.json           the bank (master projection + declared ingested items)
        │  tools/build_arena.py  -> const POOL in demo/ccarf-arena-demo.html
        ▼
the game
```

## Format

`.json` (a list, or `{"items": [...]}` / `{"cards": [...]}`) or `.jsonl` (one item per line).
Each item:

| field | required | accepted |
|---|---|---|
| `id` | yes | unique, stable, no whitespace (`DEMO-001`) |
| `domain` | yes | `1`-`5`, `"3"` or `"D3"` |
| `scenario` | yes | non-empty text |
| `question` | yes | non-empty text |
| `options` | yes | exactly four, `{"A": …}` or a list of four |
| `correct` | yes | `"B"` or a 0-based index `0`-`3` |
| `why_correct_es` | yes | non-empty text (the review shows it) |
| `subdomain` | no | free text, defaults to `""` |

Aliases are accepted so an author does not have to know the bank's field names: `q` → `question`,
`s` → `scenario`, `why` / `explanation` / `rationale` → `why_correct_es`, `answer` → `correct`,
`domain_id` → `domain`. Unknown keys are reported and ignored — never copied into the bank.

`content/sources/demo-import.json` is a worked example: six items, two of them duplicates written
with different spacing, different case and a different explanation.

## What the pipeline enforces

- **Invalid content fails the run.** Every problem is printed with the file, the item index, the id
  and the field, the exit code is 1, and the output file is left exactly as it was. There is no
  "skip the bad ones" mode.
- **Duplicates are dropped and listed.** Two items are the same when their question and their four
  options match after normalising whitespace, case and Unicode form. The first one wins and the
  report says which item it duplicated. The same check runs against the items already in the bank.
- **A conflict fails the run.** Same question and same options with a different `correct` answer is
  not a duplicate: silently keeping either copy would teach the wrong answer half the time. Fix the
  source.
- **Ids are identities.** Two different items sharing an id is an error, not something the tool
  renumbers behind your back.
- **Nothing is truncated to fit.** When the merged pool would pass `item_bank.MAX_POOL_BYTES`, the
  run is refused and the bank is not written. Cut text budget (`item_bank.BUDGET`) or split the
  content on purpose; never cut questions.
- **The master prefix never moves.** The bank is always *master projection, then the ingested items
  in source order*, and `_meta.ingested` records each source with its sha256 and counts. That is what
  lets `check_item_bank.py` keep proving bank ↔ master and bank ↔ page.

## Commands

```bash
# add a source: rebuilds the bank as master projection + this source
mise exec python@3.14.6 -- python tools/ingest.py --source content/sources/demo-import.json

# add another source without losing the ones the bank already declares
mise exec python@3.14.6 -- python tools/ingest.py --source content/sources/more.json --append

# validate and report, write nothing (what a pull request should be checked with)
mise exec python@3.14.6 -- python tools/ingest.py --source content/sources/demo-import.json --dry-run

# the bank on disk must be exactly what these sources produce, or exit 1
mise exec python@3.14.6 -- python tools/ingest.py --source content/sources/demo-import.json --check

# rebuild the master part from the flashcards checkout in the same run
CCARF_DECK=../ccar-f mise exec python@3.14.6 -- python tools/ingest.py \
  --source content/sources/demo-import.json

# the tests behind all of the above
mise exec python@3.14.6 -- python tools/test_ingest.py
```

`--report <path>` writes the same numbers as JSON (per source: sha256, items read, items kept,
duplicates dropped with the id they duplicated, near-duplicates, ignored keys; plus the bank's
item/pool/page sizes), which is what a content workstream should attach to its review.

`tools/sync_item_bank.py` writes the master-only bank and refuses when the file declares ingested
items; once a source is in, `ingest.py` (with or without `--deck`) is the tool that rebuilds the
whole bank.

After ingesting, the normal build publishes it:

```bash
mise exec python@3.14.6 -- python tools/build_arena.py   # const POOL <- the bank
mise exec python@3.14.6 -- python tools/check_item_bank.py
```
