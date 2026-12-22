#!/usr/bin/env python3
"""Tests for the content ingestion pipeline: source -> validation -> dedupe -> bank.

The pipeline exists so the item bank can grow from 301 to thousands without breaking the build:
one command validates what a source claims, drops the duplicates it finds (and says which), and
writes the artifact `tools/build_arena.py` consumes. The rules that matter:

  * invalid content fails the run with the item and the field named — nothing is ever dropped or
    truncated to make a source fit;
  * a duplicate is dropped and reported, a conflict (same question and options, different answer)
    fails the run instead of silently keeping one of the two;
  * the master prefix of the bank is untouched by ingestion, so the drift gate keeps working.

Run: mise exec python@3.14.6 -- python tools/test_ingest.py
     mise exec python@3.14.6 -- python tools/test_ingest.py --emit-scale 2000 /tmp/scale.json
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import check_item_bank  # noqa: E402
import ingest  # noqa: E402
import item_bank  # noqa: E402
import item_bank_patch  # noqa: E402

ROOT = item_bank.ROOT
BANK = item_bank.BANK_PATH
BUILT = os.path.join(ROOT, "demo/ccarf-arena-demo.html")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def write_json(path, doc):
    return write(path, json.dumps(doc, ensure_ascii=False))


def item(**fields):
    """A valid, servable item in the bank's own shape."""
    base = {
        "id": "T-001",
        "domain": 1,
        "subdomain": "1.1",
        "scenario": "A team ships an agent that reads long contracts.",
        "question": "Which change keeps the loop inside the token budget?",
        "options": {"A": "Raise the budget.", "B": "Summarise each block before the loop.",
                    "C": "Drop the citations.", "D": "Ask a bigger model."},
        "correct": "B",
        "why_correct_es": "B keeps the context small and the citations intact.",
    }
    base.update(fields)
    return base


def synthetic_source(count):
    """Test content at the weight of the real items, for the scale measurements."""
    items = []
    for index in range(count):
        domain = index % 5 + 1
        items.append({
            "id": "TEST-%04d" % index,
            "domain": domain,
            "subdomain": "%d.%d" % (domain, index % 7 + 1),
            "scenario": (
                "Synthetic scenario %d: the team runs an agent against a corpus of long support "
                "transcripts; every turn has to decide what to keep in context, what to summarise "
                "and what to drop, and the reviewer only sees the final answer and its citations. "
                "The budget is tight and the eval keeps a fixed set of golden answers." % index),
            "question": ("Synthetic question %d: which change keeps the answer faithful while the "
                         "transcript keeps growing?" % index),
            "options": {
                "A": "Option A %d: raise the context budget and stop citing the source lines." % index,
                "B": "Option B %d: summarise the oldest turns and keep the citations." % index,
                "C": "Option C %d: drop the oldest turns without a summary." % index,
                "D": "Option D %d: ask the model to remember everything without tool calls." % index,
            },
            "correct": "ABCD"[index % 4],
            "why_correct_es": (
                "Synthetic explanation %d: summarising the oldest turns keeps the budget while the "
                "citations stay checkable; dropping them or the transcript itself breaks the audit "
                "trail the reviewer depends on." % index),
        })
    return items


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ingest-")
        self.addCleanup(shutil.rmtree, self.tmp)

    def source(self, items, name="source.json"):
        return write_json(os.path.join(self.tmp, name), items)

    def out(self, name="bank.json"):
        return os.path.join(self.tmp, name)

    def base_bank(self):
        """The real bank, copied so nothing here can touch the committed file."""
        text = read(BANK)
        path = write(self.out("base-bank.json"), text)
        return path, item_bank.load_bank(path)


class LoadSource(Base):
    def test_json_array(self):
        path = self.source([item()])
        self.assertEqual(len(ingest.load_source(path)), 1)

    def test_json_object_with_items(self):
        path = self.source({"items": [item(), item(id="T-002", question="Another one?")]})
        self.assertEqual(len(ingest.load_source(path)), 2)

    def test_json_object_with_cards(self):
        path = self.source({"cards": [item()]})
        self.assertEqual(len(ingest.load_source(path)), 1)

    def test_jsonl_counts_lines(self):
        path = write(os.path.join(self.tmp, "source.jsonl"),
                     "\n".join(json.dumps(item(id="T-%03d" % i, question="Question %d?" % i))
                               for i in range(3)) + "\n")
        loaded = ingest.load_source(path)
        self.assertEqual(len(loaded), 3)
        self.assertEqual(loaded[1].where, "source.jsonl line 2")

    def test_a_missing_file_says_so(self):
        with self.assertRaises(ingest.IngestError) as caught:
            ingest.load_source(os.path.join(self.tmp, "nope.json"))
        self.assertIn("no such source", str(caught.exception))

    def test_broken_json_names_the_file(self):
        path = write(os.path.join(self.tmp, "broken.json"), "[{\"id\": ")
        with self.assertRaises(ingest.IngestError) as caught:
            ingest.load_source(path)
        self.assertIn("broken.json", str(caught.exception))
        self.assertIn("not valid JSON", str(caught.exception))

    def test_an_unknown_extension_is_refused(self):
        path = write(os.path.join(self.tmp, "source.txt"), "id,question")
        with self.assertRaises(ingest.IngestError) as caught:
            ingest.load_source(path)
        self.assertIn(".json", str(caught.exception))

    def test_an_empty_source_is_refused(self):
        path = self.source([])
        with self.assertRaises(ingest.IngestError) as caught:
            ingest.load_source(path)
        self.assertIn("no items", str(caught.exception))


class Normalize(unittest.TestCase):
    def test_the_bank_shape_passes_through(self):
        got = ingest.normalize(item())
        self.assertEqual(set(got), set(item_bank.ITEM_KEYS))
        self.assertEqual(got["correct"], "B")

    def test_letters_become_an_index_and_back(self):
        got = ingest.normalize(item(options=["a", "b", "c", "d"], correct=2))
        self.assertEqual(got["options"], {"A": "a", "B": "b", "C": "c", "D": "d"})
        self.assertEqual(got["correct"], "C")

    def test_a_lowercase_letter_answer_is_accepted(self):
        self.assertEqual(ingest.normalize(item(correct="d"))["correct"], "D")

    def test_aliases_are_understood(self):
        raw = {"id": "X-1", "domain": "D2", "scenario": "S", "q": "Why?", "why": "Because.",
               "options": {"A": "1", "B": "2", "C": "3", "D": "4"}, "answer": "A"}
        got = ingest.normalize(raw)
        self.assertEqual(got["question"], "Why?")
        self.assertEqual(got["why_correct_es"], "Because.")
        self.assertEqual(got["domain"], 2)

    def test_domain_accepts_a_digit_string(self):
        self.assertEqual(ingest.normalize(item(domain="4"))["domain"], 4)

    def test_subdomain_is_optional(self):
        raw = item()
        raw.pop("subdomain")
        self.assertEqual(ingest.normalize(raw)["subdomain"], "")

    def test_unknown_keys_are_reported_not_copied(self):
        raw = item(tags=["x"], source_url="https://example.test")
        self.assertEqual(ingest.ignored_keys(raw), ["source_url", "tags"])
        self.assertNotIn("tags", ingest.normalize(raw))

    def assert_rejected(self, raw, *fragments):
        with self.assertRaises(ValueError) as caught:
            ingest.normalize(raw, "source.json item 4")
        message = str(caught.exception)
        self.assertIn("source.json item 4", message)
        for fragment in fragments:
            self.assertIn(fragment, message)

    def test_a_bad_domain_is_named(self):
        self.assert_rejected(item(domain=9), "domain", "1-5")

    def test_the_question_cannot_be_empty(self):
        self.assert_rejected(item(question="   "), "question", "empty")

    def test_the_scenario_cannot_be_empty(self):
        self.assert_rejected(item(scenario=""), "scenario", "empty")

    def test_the_explanation_cannot_be_empty(self):
        self.assert_rejected(item(why_correct_es=""), "why_correct_es", "empty")

    def test_three_options_are_refused(self):
        self.assert_rejected(item(options={"A": "1", "B": "2", "C": "3"}), "options", "four")

    def test_five_options_are_refused(self):
        self.assert_rejected(item(options=["1", "2", "3", "4", "5"]), "options", "four")

    def test_an_empty_option_is_refused(self):
        self.assert_rejected(item(options={"A": "1", "B": "", "C": "3", "D": "4"}), "option B",
                             "empty")

    def test_two_identical_options_are_refused(self):
        self.assert_rejected(item(options={"A": "same", "B": "same", "C": "3", "D": "4"}),
                             "options", "same text")

    def test_a_correct_answer_outside_a_d_is_named(self):
        self.assert_rejected(item(correct="E"), "correct", "A-D")

    def test_an_index_outside_the_four_options_is_named(self):
        self.assert_rejected(item(options=["1", "2", "3", "4"], correct=7), "correct", "0-3")

    def test_a_missing_id_is_named(self):
        raw = item()
        raw.pop("id")
        self.assert_rejected(raw, "id", "missing")

    def test_a_duplicate_option_letter_set_is_refused(self):
        self.assert_rejected(item(options={"A": "1", "B": "2", "C": "3", "D": "4", "E": "5"}),
                             "options", "four")


class Dedupe(Base):
    def test_the_same_item_twice_is_dropped_once(self):
        result = ingest.run(sources=[self.source([item(), item(id="T-002")])],
                            base_path=self.base_bank()[0], dry_run=True)
        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.bank["items"]), 302)
        dropped = result.report["sources"][0]["dropped"]
        self.assertEqual(len(dropped), 1)
        self.assertEqual(dropped[0]["id"], "T-002")
        self.assertEqual(dropped[0]["duplicate_of"], "T-001")
        self.assertIn("duplicate", result.report["sources"][0]["dropped"][0]["reason"])

    def test_whitespace_and_case_do_not_hide_a_duplicate(self):
        twin = item(id="T-002", question="  WHICH change keeps   the loop inside the token budget? ")
        result = ingest.run(sources=[self.source([item(), twin])], base_path=self.base_bank()[0],
                            dry_run=True)
        self.assertEqual(len(result.bank["items"]), 302, result.report)

    def test_an_item_already_in_the_bank_is_dropped(self):
        existing = item_bank.load_bank()["items"][0]
        result = ingest.run(sources=[self.source([existing])], base_path=self.base_bank()[0],
                            dry_run=True)
        self.assertEqual(len(result.bank["items"]), 301)
        dropped = result.report["sources"][0]["dropped"][0]
        self.assertIn("already in the bank", dropped["reason"])

    def test_the_same_question_with_other_options_is_kept_and_flagged(self):
        other = item(id="T-002", options={"A": "x", "B": "y", "C": "z", "D": "w"})
        result = ingest.run(sources=[self.source([item(), other])], base_path=self.base_bank()[0],
                            dry_run=True)
        self.assertEqual(len(result.bank["items"]), 303)
        self.assertTrue(result.report["sources"][0]["near"])
        self.assertIn("T-001", result.report["sources"][0]["near"][0]["ids"])

    def test_a_conflicting_answer_fails_the_run(self):
        twin = item(id="T-002", correct="C")
        result = ingest.run(sources=[self.source([item(), twin])],
                            base_path=self.base_bank()[0], dry_run=True)
        self.assertTrue(result.errors, result.report)
        self.assertIn("T-001", " ".join(result.errors))
        self.assertIn("answer", " ".join(result.errors).lower())

    def test_two_items_with_one_id_fail_the_run(self):
        result = ingest.run(sources=[self.source(
            [item(), item(question="A different question?", id="T-001")])],
            base_path=self.base_bank()[0], dry_run=True)
        self.assertTrue(result.errors)
        self.assertIn("share the id", " ".join(result.errors))


class Merge(Base):
    def test_the_bank_grows_and_the_master_prefix_is_untouched(self):
        base_path, base = self.base_bank()
        result = ingest.run(sources=[self.source([item(), item(id="T-002",
                                                               question="Second question?")])],
                            base_path=base_path, out_path=self.out(), write=True)
        self.assertEqual(result.errors, [])
        bank = item_bank.load_bank(self.out())
        self.assertEqual(len(bank["items"]), 303)
        self.assertEqual(bank["items"][:301], base["items"])
        self.assertEqual(bank["_meta"]["source_sha256"], base["_meta"]["source_sha256"])
        self.assertEqual(bank["_meta"]["items"], 303)
        self.assertEqual(bank["_meta"]["ingested"][0]["items"], 2)
        self.assertEqual(len(item_bank.pool_from_bank(bank)), 303)

    def test_the_ingested_questions_reach_the_pool(self):
        base_path, _ = self.base_bank()
        ingest.run(sources=[self.source([item(id="T-099", question="Third question?")])],
                   base_path=base_path, out_path=self.out(), write=True)
        pool = item_bank.pool_from_bank(item_bank.load_bank(self.out()))
        self.assertEqual(pool[-1]["q"], "Third question?")

    def test_running_twice_produces_the_same_bytes(self):
        base_path, _ = self.base_bank()
        source = self.source([item(), item(id="T-002", question="Second question?")])
        ingest.run(sources=[source], base_path=base_path, out_path=self.out(), write=True)
        first = read(self.out())
        ingest.run(sources=[source], base_path=base_path, out_path=self.out(), write=True)
        self.assertEqual(read(self.out()), first)

    def test_a_second_source_is_appended_to_the_declared_set(self):
        base_path, _ = self.base_bank()
        one = self.source([item()], name="one.json")
        two = self.source([item(id="T-002", question="Second question?")], name="two.json")
        ingest.run(sources=[one], base_path=base_path, out_path=self.out(), write=True)
        ingest.run(sources=[two], base_path=self.out(), out_path=self.out(), write=True,
                   append=True)
        bank = item_bank.load_bank(self.out())
        self.assertEqual(len(bank["items"]), 303)
        self.assertEqual([s["source"].rsplit("/", 1)[-1] for s in bank["_meta"]["ingested"]],
                         ["one.json", "two.json"])

    def test_a_declared_source_that_vanished_fails_instead_of_being_lost(self):
        base_path, _ = self.base_bank()
        one = self.source([item()], name="one.json")
        ingest.run(sources=[one], base_path=base_path, out_path=self.out(), write=True)
        os.unlink(one)
        result = ingest.run(sources=[], base_path=self.out(), out_path=self.out("b2.json"),
                            write=True, append=True)
        self.assertTrue(result.errors)
        self.assertIn("gone", " ".join(result.errors))
        self.assertFalse(os.path.exists(self.out("b2.json")))

    def test_without_ingested_sources_the_file_is_the_master_projection(self):
        base_path, base = self.base_bank()
        result = ingest.run(sources=[], base_path=base_path, out_path=self.out(), write=True)
        self.assertEqual(read(self.out()), item_bank.dump_bank(base))
        self.assertNotIn("ingested", item_bank.load_bank(self.out())["_meta"])

    def test_the_gate_accepts_a_bank_with_declared_ingested_items(self):
        base_path, _ = self.base_bank()
        ingest.run(sources=[self.source([item()])], base_path=base_path,
                   out_path=self.out(), write=True)
        page = self.out("page.html")
        write(page, item_bank_patch.apply(read(BUILT + ".bak"),
                                          bank=item_bank.load_bank(self.out())))
        code, out = check_item_bank.run(built=page, bank_path=self.out(), deck=None)
        self.assertEqual(code, 0, out)

    def test_the_master_comparison_rejects_undeclared_extra_items(self):
        deck = check_item_bank.find_deck()
        if not deck:
            self.skipTest("flashcards master not found (set CCARF_DECK)")
        base_path, _ = self.base_bank()
        ingest.run(sources=[self.source([item()])], base_path=base_path,
                   out_path=self.out(), write=True)
        bank = item_bank.load_bank(self.out())
        self.assertEqual(check_item_bank.compare_master(bank, deck), [])
        bank["_meta"].pop("ingested")
        findings = check_item_bank.compare_master(bank, deck)
        self.assertTrue(findings)
        self.assertIn("serves", " ".join(findings))


class InvalidContent(Base):
    """AC2: invalid content fails with the item and field named, and nothing is written."""

    def test_the_cli_exits_one_and_names_the_item_and_field(self):
        out = self.out()
        write(out, "unchanged")
        source = self.source([item(), item(id="T-002", correct="Z", question="Broken?")])
        proc = subprocess.run([sys.executable, os.path.join(HERE, "ingest.py"),
                               "--source", source, "--out", out],
                              capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("item 1", proc.stdout)
        self.assertIn("T-002", proc.stdout)
        self.assertIn("correct", proc.stdout)
        self.assertIn("nothing was written", proc.stdout)
        self.assertEqual(read(out), "unchanged")

    def test_every_bad_item_is_reported_not_just_the_first(self):
        broken = [item(id="T-100", domain=7), item(id="T-101", question=""),
                  item(id="T-102", options=["1", "2", "3"])]
        result = ingest.run(sources=[self.source(broken)], base_path=self.base_bank()[0],
                            dry_run=True)
        text = "\n".join(result.errors)
        for ident in ("T-100", "T-101", "T-102"):
            self.assertIn(ident, text)

    def test_a_source_where_nothing_is_valid_fails(self):
        result = ingest.run(sources=[self.source([item(id="T-1", domain=0)])],
                            base_path=self.base_bank()[0], dry_run=True)
        self.assertTrue(result.errors)
        self.assertIsNone(result.bank)

    def test_a_broken_source_is_an_error_not_a_traceback(self):
        path = write(os.path.join(self.tmp, "broken.json"), "{}")
        result = ingest.run(sources=[path], base_path=self.base_bank()[0], dry_run=True)
        self.assertTrue(result.errors)
        self.assertIn("items", " ".join(result.errors))

    def test_the_run_refuses_to_shrink_the_bank_silently(self):
        # a source of duplicates must not end up as "0 items written, all fine"
        base_path, base = self.base_bank()
        result = ingest.run(sources=[self.source([base["items"][0]])], base_path=base_path,
                            dry_run=True)
        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.bank["items"]), 301)
        self.assertIn("dropped", result.report_text())


class SizeGate(Base):
    def test_a_bank_that_would_make_the_page_absurd_is_refused(self):
        out = self.out()
        result = ingest.run(sources=[self.source([item(id="T-%03d" % i,
                                                       question="Question %d?" % i)
                                                  for i in range(20)])],
                            base_path=self.base_bank()[0], out_path=out, write=True,
                            max_pool_bytes=1000)
        self.assertTrue(result.errors)
        self.assertIn("truncated", " ".join(result.errors))
        self.assertFalse(os.path.exists(out))

    def test_the_refusal_quotes_the_ceiling_and_the_measured_size(self):
        result = ingest.run(sources=[self.source([item(id="T-%03d" % i,
                                                       question="Question %d?" % i)
                                                  for i in range(20)])],
                            base_path=self.base_bank()[0], dry_run=True, max_pool_bytes=1000)
        message = " ".join(result.errors)
        self.assertIn("1,000", message)
        self.assertIn("bytes", message)


class Scale(Base):
    """AC3: the expanded bank still builds a page the game can serve."""

    def test_two_thousand_more_questions_build_a_page_within_budget(self):
        base_path, _ = self.base_bank()
        source = self.source(synthetic_source(2000), name="scale-2000.json")
        out = self.out("bank-2000.json")
        started = time.time()
        result = ingest.run(sources=[source], base_path=base_path, out_path=out, write=True)
        elapsed = time.time() - started
        self.assertEqual(result.errors, [])
        bank = item_bank.load_bank(out)
        self.assertEqual(len(bank["items"]), 2301)

        seed = read(BUILT + ".bak")
        page = item_bank_patch.apply(seed, bank=bank)
        pool = check_item_bank.extract_pool(page)
        self.assertEqual(len(pool), 2301)
        self.assertEqual(pool[0]["q"], bank["items"][0]["question"])
        self.assertEqual(pool[-1]["q"], bank["items"][-1]["question"])
        self.assertLess(elapsed, 30, "ingesting 2,000 items took %.1fs" % elapsed)

        # What ships is the built page with the pool swapped: the seed still carries the models the
        # build replaces, so measuring the seed would count 4.5 MB of geometry.
        current = check_item_bank.extract_pool(read(BUILT))
        pool_bytes = len(item_bank.pool_json(pool))
        page_bytes = (len(read(BUILT)) - len(item_bank.pool_json(current)) + pool_bytes)
        self.assertLess(pool_bytes, item_bank.MAX_POOL_BYTES,
                        "the pool with 2,301 questions is %d bytes" % pool_bytes)
        self.assertLess(page_bytes, ingest.SCALE_CEILING_PAGE_BYTES,
                        "the page with 2,301 questions is %d bytes" % page_bytes)
        # the growth is the pool, not the rest of the page
        self.assertEqual(page_bytes - len(read(BUILT)), pool_bytes - len(item_bank.pool_json(current)))


class Cli(Base):
    def test_sync_refuses_to_overwrite_a_bank_with_ingested_items(self):
        # tools/sync_item_bank.py writes the master-only bank: running it after an ingest would drop
        # the ingested items without saying so, so it refuses and names the tool that can rebuild both
        deck = check_item_bank.find_deck()
        if not deck:
            self.skipTest("flashcards master not found (set CCARF_DECK)")
        base_path, _ = self.base_bank()
        ingest.run(sources=[self.source([item()])], base_path=base_path,
                   out_path=self.out(), write=True)
        before = read(self.out())
        proc = subprocess.run([sys.executable, os.path.join(HERE, "sync_item_bank.py"),
                               "--deck", deck, "--out", self.out()],
                              capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("REFUSED", proc.stdout)
        self.assertIn("tools/ingest.py", proc.stdout)
        self.assertEqual(read(self.out()), before)

    def test_the_committed_demo_source_ingests_and_dedupes(self):
        demo = os.path.join(ROOT, "content/sources/demo-import.json")
        self.assertTrue(os.path.exists(demo), demo)
        out = self.out()
        proc = subprocess.run([sys.executable, os.path.join(HERE, "ingest.py"),
                               "--source", demo, "--out", out, "--base", BANK],
                              capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("duplicate", proc.stdout)
        self.assertIn("wrote", proc.stdout)
        bank = item_bank.load_bank(out)
        self.assertEqual(len(bank["items"]), 301 + 4)

    def test_check_mode_reports_drift_without_writing(self):
        source = self.source([item()])
        out = self.out()
        ingest.run(sources=[source], base_path=BANK, out_path=out, write=True)
        code = ingest.main(["--source", source, "--base", BANK, "--out", out, "--check"])
        self.assertEqual(code, 0)
        write(out, read(BANK))
        code = ingest.main(["--source", source, "--base", BANK, "--out", out, "--check"])
        self.assertEqual(code, 1)

    def test_the_report_file_carries_the_counts(self):
        report = self.out("report.json")
        source = self.source([item(), item(id="T-002")])
        proc = subprocess.run([sys.executable, os.path.join(HERE, "ingest.py"),
                               "--source", source, "--base", BANK, "--out", self.out(),
                               "--report", report],
                              capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        doc = json.loads(read(report))
        self.assertEqual(doc["sources"][0]["read"], 2)
        self.assertEqual(doc["sources"][0]["dropped_duplicates"], 1)
        self.assertEqual(doc["bank"]["items"], 302)
        self.assertGreater(doc["bank"]["pool_bytes"], 0)
        self.assertRegex(doc["sources"][0]["sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    if "--emit-scale" in sys.argv:
        position = sys.argv.index("--emit-scale")
        count = int(sys.argv[position + 1])
        target = sys.argv[position + 2]
        write_json(target, synthetic_source(count))
        print("wrote %s — %d synthetic items" % (target, count))
        sys.exit(0)
    unittest.main(verbosity=2)
