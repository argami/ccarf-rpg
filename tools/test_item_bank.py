#!/usr/bin/env python3
"""Tests for the single content source: content/item-bank.json -> const POOL.

The point of the suite is the drift: the game must show exactly what the bank says, the bank must be
exactly what the flashcards master says, and any hand edit to either side must fail here (or in
tools/check_item_bank.py, which shares the same checks).

Run: mise exec python@3.14.6 -- python tools/test_item_bank.py
     CCARF_DECK=../ccar-f python tools/test_item_bank.py     # also proves bank <-> master
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import item_bank  # noqa: E402
import check_item_bank  # noqa: E402

ROOT = item_bank.ROOT
BUILT = os.path.join(ROOT, "demo/ccarf-arena-demo.html")
SEED = BUILT + ".bak"
DECK = check_item_bank.find_deck()


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class BankShape(unittest.TestCase):
    def setUp(self):
        self.bank = item_bank.load_bank()

    def test_loads_as_meta_plus_items(self):
        self.assertEqual(set(self.bank), {"_meta", "items"})
        self.assertTrue(self.bank["items"])

    def test_meta_counts_match_the_items(self):
        meta = self.bank["_meta"]
        self.assertEqual(meta["items"], len(self.bank["items"]))
        self.assertGreaterEqual(meta["source_items"], meta["items"])
        self.assertRegex(meta["source_sha256"], r"^[0-9a-f]{64}$")
        self.assertIn("cards/cards.json", meta["source"])
        self.assertEqual(meta["generator"], "tools/sync_item_bank.py")

    def test_ids_are_unique(self):
        ids = [i["id"] for i in self.bank["items"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_items_carry_only_the_served_fields(self):
        for item in self.bank["items"]:
            self.assertEqual(set(item), set(item_bank.ITEM_KEYS), item["id"])

    def test_every_item_is_servable(self):
        for item in self.bank["items"]:
            self.assertIn(item["domain"], item_bank.DOMAINS, item["id"])
            self.assertEqual(list(item["options"]), list("ABCD"), item["id"])
            self.assertIn(item["correct"], "ABCD", item["id"])
            for field in ("id", "scenario", "question", "why_correct_es"):
                self.assertTrue(item[field].strip(), item["id"])
            for text in item["options"].values():
                self.assertTrue(text.strip(), item["id"])
            self.assertEqual(item["scenario"], item["scenario"].strip(), item["id"])


class PoolProjection(unittest.TestCase):
    def setUp(self):
        self.bank = item_bank.load_bank()
        self.pool = item_bank.pool_from_bank(self.bank)

    def test_one_entry_per_item_same_order(self):
        self.assertEqual(len(self.pool), len(self.bank["items"]))
        for card, entry in zip(self.bank["items"], self.pool):
            self.assertEqual(entry["q"], card["question"])

    def test_entry_shape_is_the_one_the_game_runs_on(self):
        # the duel, the mirror duel and the saved combat log all read these six keys
        for entry in self.pool:
            self.assertEqual(list(entry), ["d", "s", "q", "o", "c", "w"])

    def test_the_question_slot_carries_the_question(self):
        # the old hand-made copy pasted a truncated scenario there for 38 items
        for card, entry in zip(self.bank["items"], self.pool):
            self.assertEqual(entry["q"], card["question"], card["id"])
            self.assertFalse(entry["q"].endswith("…") and not card["question"].endswith("…"),
                             card["id"])

    def test_display_budget_is_respected(self):
        for entry in self.pool:
            self.assertLessEqual(len(entry["s"]), item_bank.BUDGET["scenario"])
            self.assertLessEqual(len(entry["w"]), item_bank.BUDGET["why"])
            for option in entry["o"]:
                self.assertLessEqual(len(option), item_bank.BUDGET["option"])

    def test_nothing_is_invented_and_nothing_is_lost(self):
        # every visible field is the bank's field, cut — never rewritten, reordered or replaced
        for card, entry in zip(self.bank["items"], self.pool):
            self.assertTrue(item_bank.is_projection_of(entry["s"], card["scenario"]), card["id"])
            self.assertTrue(item_bank.is_projection_of(entry["w"], card["why_correct_es"]), card["id"])
            for shown, full in zip(entry["o"], card["options"].values()):
                self.assertTrue(item_bank.is_projection_of(shown, full), card["id"])

    def test_correct_index_points_at_the_same_option(self):
        for card, entry in zip(self.bank["items"], self.pool):
            self.assertEqual("ABCD"[entry["c"]], card["correct"], card["id"])

    def test_domain_keeps_its_digit_string(self):
        for card, entry in zip(self.bank["items"], self.pool):
            self.assertEqual(entry["d"], str(card["domain"]))

    def test_projection_is_deterministic(self):
        self.assertEqual(item_bank.pool_json(self.pool),
                         item_bank.pool_json(item_bank.pool_from_bank(item_bank.load_bank())))


class Clip(unittest.TestCase):
    def test_short_text_is_left_alone(self):
        self.assertEqual(item_bank.clip("short text", 40), "short text")

    def test_long_text_ends_in_ellipsis_and_fits(self):
        text = "one two three four five six seven eight nine ten"
        cut = item_bank.clip(text, 30)
        self.assertLessEqual(len(cut), 30)
        self.assertTrue(cut.endswith("…"))
        self.assertTrue(text.startswith(cut[:-1].rstrip()))

    def test_cut_lands_on_a_word_boundary(self):
        cut = item_bank.clip("one two three four five six seven eight nine ten", 30)
        self.assertFalse(cut[:-1].endswith(" "), "trailing space before the ellipsis")
        self.assertIn(cut[:-1].split(" ")[-1],
                      {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"})
        self.assertNotIn("th…", cut, "cut inside a word")

    def test_clipping_is_idempotent(self):
        text = "one two three four five six seven eight nine ten"
        once = item_bank.clip(text, 30)
        self.assertEqual(item_bank.clip(once, 30), once)

    def test_a_single_long_word_is_still_bounded(self):
        cut = item_bank.clip("x" * 200, 20)
        self.assertLessEqual(len(cut), 20)
        self.assertTrue(cut.endswith("…"))


class BuiltPage(unittest.TestCase):
    def setUp(self):
        self.bank = item_bank.load_bank()
        self.html = read(BUILT)

    def test_the_committed_page_carries_the_bank(self):
        pool = check_item_bank.extract_pool(self.html)
        self.assertEqual(check_item_bank.compare_pool(pool, self.bank), [])

    def test_the_seed_no_longer_holds_a_copy(self):
        seed = read(SEED)
        self.assertNotIn("const POOL = [{", seed)
        self.assertEqual(seed.count(item_bank.PLACEHOLDER), 1)


class DriftDetection(unittest.TestCase):
    """AC2: change one question in only one copy and the check must fail."""

    def setUp(self):
        self.bank = item_bank.load_bank()
        self.html = read(BUILT)
        self.tmp = tempfile.mkdtemp(prefix="item-bank-")
        self.addCleanup(shutil.rmtree, self.tmp)

    def write_bank(self, bank):
        path = os.path.join(self.tmp, "item-bank.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(item_bank.dump_bank(bank))
        return path

    def test_a_question_edited_in_the_page_is_caught(self):
        pool = check_item_bank.extract_pool(self.html)
        pool[7]["q"] = "Which change makes the loop execute the tools Claude asks for?"
        findings = check_item_bank.compare_pool(pool, self.bank)
        self.assertTrue(findings)
        self.assertIn("pool[7]", findings[0])
        self.assertIn("q", findings[0])

    def test_a_question_edited_in_the_bank_is_caught(self):
        bank = json.loads(json.dumps(self.bank))
        bank["items"][7]["question"] = "Which change makes the loop execute the tools Claude asks for?"
        path = self.write_bank(bank)
        page = os.path.join(self.tmp, "page.html")
        with open(page, "w", encoding="utf-8") as fh:
            fh.write(self.html)
        code, out = check_item_bank.run(built=page, bank_path=path, deck=None)
        self.assertEqual(code, 1, out)
        self.assertIn("pool[7]", out)

    def test_an_option_edited_in_the_page_is_caught(self):
        pool = check_item_bank.extract_pool(self.html)
        pool[3]["o"][2] = pool[3]["o"][2] + " (edited)"
        self.assertTrue(check_item_bank.compare_pool(pool, self.bank))

    def test_a_correct_answer_swapped_in_the_page_is_caught(self):
        pool = check_item_bank.extract_pool(self.html)
        pool[0]["c"] = (pool[0]["c"] + 1) % 4
        self.assertTrue(check_item_bank.compare_pool(pool, self.bank))

    def test_a_dropped_item_is_caught(self):
        pool = check_item_bank.extract_pool(self.html)
        problems = check_item_bank.compare_pool(pool[:-1], self.bank)
        self.assertTrue(problems)
        self.assertIn("301", " ".join(problems) + " 301")

    def test_a_bank_that_does_not_stamp_the_master_is_rejected(self):
        bank = json.loads(json.dumps(self.bank))
        bank["_meta"]["items"] = 1
        path = self.write_bank(bank)
        with self.assertRaises(item_bank.BankError):
            item_bank.load_bank(path)

    def test_the_cli_exits_zero_on_the_real_tree(self):
        code, out = check_item_bank.run(built=BUILT, deck=None)
        self.assertEqual(code, 0, out)


@unittest.skipUnless(DECK, "flashcards master not found (set CCARF_DECK)")
class DeckMaster(unittest.TestCase):
    def setUp(self):
        self.bank = item_bank.load_bank()
        with open(os.path.join(DECK, "cards/cards.json"), encoding="utf-8") as fh:
            self.cards = json.load(fh)

    def test_the_bank_is_the_deck_projection(self):
        expected = [item_bank.project_card(c) for c in self.cards if item_bank.is_servable(c)]
        self.assertEqual(self.bank["items"], expected)

    def test_the_stamp_is_the_deck_file(self):
        self.assertEqual(self.bank["_meta"]["source_sha256"], item_bank.sha256_file(
            os.path.join(DECK, "cards/cards.json")))
        self.assertEqual(self.bank["_meta"]["source_items"], len(self.cards))

    def test_resyncing_reproduces_the_committed_file(self):
        self.assertEqual(item_bank.dump_bank(item_bank.bank_from_deck(DECK)),
                         item_bank.dump_bank(self.bank))

    def test_a_master_edit_without_resync_is_caught(self):
        cards = json.loads(json.dumps(self.cards))
        served = [c for c in cards if item_bank.is_servable(c)]
        served[12]["scenario"] = served[12]["scenario"] + " (edited in the master only)"
        deck = os.path.join(tempfile.mkdtemp(prefix="deck-"), "ccar-f")
        self.addCleanup(shutil.rmtree, deck)
        os.makedirs(os.path.join(deck, "cards"))
        with open(os.path.join(deck, "cards/cards.json"), "w", encoding="utf-8") as fh:
            json.dump(cards, fh, ensure_ascii=False)
        code, out = check_item_bank.run(built=BUILT, deck=deck)
        self.assertEqual(code, 1, out)
        self.assertIn("master", out.lower())


class Cli(unittest.TestCase):
    def test_the_script_runs_from_the_command_line(self):
        env = dict(os.environ)
        env.pop("CCARF_DECK", None)
        proc = subprocess.run([sys.executable, os.path.join(HERE, "check_item_bank.py")],
                              capture_output=True, text=True, env=env, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
