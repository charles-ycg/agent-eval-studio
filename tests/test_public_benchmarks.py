"""Offline source and parser checks using synthetic files only."""

import hashlib
import json
import tarfile
import unittest
from io import BytesIO
from pathlib import Path
from ssl import SSLCertVerificationError
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit
from zipfile import ZipFile

from agent_eval import public_benchmarks as public
from agent_eval.model_data import grade, render_prompt
from benchmarks.public_tasks.run import DIGESTS, REVISION


def archive(files):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as package:
        for name, data in files.items():
            package.writestr(name, data)
    return buffer.getvalue()


class PublicBenchmarkTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name, "local-source")
        self.entries = {entry["id"]: entry for entry in public.catalog()}
        network = patch.object(public, "HTTPSConnection")
        self.connect = network.start()
        self.addCleanup(network.stop)
        self.connection = self.connect.return_value
        self.response = self.connection.getresponse.return_value
        self.response.status = 200

    def load(self, name, data, count=1, *, download=False):
        entry = dict(self.entries[name], count=count, bytes=len(data),
                     sha256=hashlib.sha256(data).hexdigest())
        with patch.object(public, "catalog", return_value=[entry]):
            if download:
                self.response.read.return_value = data
                return public.load_public(name, download=True)
            self.source.write_bytes(data)
            return public.load_public(name, source=self.source)

    def test_catalog_is_offline_and_agrees_with_published_bbh_revision(self):
        self.assertEqual({k: v["count"] for k, v in self.entries.items()},
                         {"gsm8k": 1319, "bbh-word-sorting": 250, "bbh-dyck-languages": 250,
                          "cmmlu": 11582, "cmmlu-computer-science": 204, "mmlu": 14042, "ceval-val": 1346,
                          "truthfulqa-mc": 790})
        for entry in self.entries.values():
            self.assertRegex(entry["sha256"], r"^[a-f0-9]{64}$")
            self.assertTrue(entry["source"].startswith("https://"))
            self.assertTrue(entry["license"])
        for task, digest in DIGESTS.items():
            entry = self.entries["bbh-" + task.replace("_", "-")]
            self.assertEqual((entry["version"], entry["sha256"]), (REVISION, digest))
        self.entries["gsm8k"]["source"] = "https://untrusted.invalid"
        self.assertNotIn("untrusted", str(public.catalog()))
        self.connect.assert_not_called()

    def test_only_explicit_download_of_fixed_sources(self):
        for name, kwargs in [
            ("https://untrusted.invalid", {"download": True}), ("gsm8k", {}),
            ("gsm8k", {"source": self.source, "download": True}), ("gsm8k", {"download": 1}),
            ("gsm8k", {"source": "https://untrusted.invalid"}), ("ceval-val", {"download": True}),
        ]:
            with self.subTest(name=name, kwargs=kwargs), self.assertRaises(ValueError) as error:
                public.load_public(name, **kwargs)
            self.assertNotIn("untrusted", str(error.exception))
        self.connect.assert_not_called()

    def test_gsm8k_local_and_bounded_https_have_identical_answers_without_solutions(self):
        data = b'{"question":"Toy sum?","answer":"secret rationale\\n#### -1,250"}\n'
        local = self.load("gsm8k", data)
        self.connect.assert_not_called()
        remote = self.load("gsm8k", data, download=True)
        self.assertEqual(remote, local)
        self.assertEqual(local["sha256"], hashlib.sha256(data).hexdigest())
        item, = local["items"]
        self.assertEqual(item["answer"], "-1,250")
        self.assertEqual(grade(item["metric"], item["answer"], "-1250")[0], "correct")
        self.assertIn("only the final number", render_prompt(item))
        for value in ("secret", "####", "1,250"):
            self.assertNotIn(value, render_prompt(item))
        url = urlsplit(self.entries["gsm8k"]["source"])
        self.connect.assert_called_once_with(url.hostname, timeout=30)
        self.assertEqual(self.connection.request.call_args.args, ("GET", url.path))
        self.response.read.assert_called_once_with(len(data) + 1)
        self.connection.close.assert_called_once()
        self.response.close.assert_called_once()

    def test_reject_redirects_timeouts_and_cert_errors_without_remote_details(self):
        self.response.status = 302
        with self.assertRaisesRegex(ValueError, "Redirects"):
            public.load_public("gsm8k", download=True)
        self.response.read.assert_not_called()
        self.connection.request.assert_called_once()
        for failure in (TimeoutError, SSLCertVerificationError):
            self.connection.request.side_effect = failure("secret")
            with self.assertRaises(ValueError) as error:
                public.load_public("gsm8k", download=True)
            self.assertNotIn("secret", str(error.exception))

    def test_hash_checked_before_parsing_even_for_same_length_data(self):
        size = self.entries["gsm8k"]["bytes"]
        self.source.write_bytes(b"!" * size)
        self.response.read.return_value = b"!" * (size + 1)
        with patch.object(public, "loads") as parser:
            for args in ({"source": self.source}, {"download": True}):
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    public.load_public("gsm8k", **args)
            parser.assert_not_called()
        self.response.read.assert_called_once_with(size + 1)

    def test_bbh_preserves_warning_separately_from_exact_generation_prompt(self):
        for task, target in (("word-sorting", "alder zenith"), ("dyck-languages", "] }")):
            data = json.dumps({"canary": "fixture warning",
                               "examples": [{"input": "Toy prompt", "target": target}]}).encode()
            dataset = self.load("bbh-" + task, data)
            self.assertEqual(dataset["canary"], "fixture warning")
            item, = dataset["items"]
            self.assertEqual((item["metric"], item["answer"]), ("exact", target))
            self.assertIn("single spaces", item["prompt"])
            self.assertNotIn(target, item["prompt"])
            self.assertNotIn(dataset["canary"], item["prompt"])

    def test_cmmlu_zip_and_standalone_match_and_keep_repeated_questions(self):
        csv = ',Question,A,B,C,D,Answer\n0,"甲,乙",甲,乙,丙,丁,C\n1,"甲,乙",甲,乙,丙,丁,C\n'.encode()
        prefix = "CMMLU-" + self.entries["cmmlu"]["version"] + "/data/"
        data = archive({prefix + "test/computer_science.csv": csv, prefix + "dev/unused.csv": b"invalid",
                        prefix + "test/../outside.csv": b"invalid"})
        items = self.load("cmmlu", data, 2)["items"]
        self.assertEqual(items, self.load("cmmlu-computer-science", csv, 2)["items"])
        self.assertNotEqual(items[0]["id"], items[1]["id"])
        self.assertEqual(items[0]["prompt"], "甲,乙")
        self.assertEqual(items[0]["choices"], ["甲", "乙", "丙", "丁"])
        self.assertEqual(render_prompt(items[0]).count("C. 丙"), 1)

    def test_ceval_only_reads_validation_rows_and_uses_subject_ids(self):
        csv = b"id,question,A,B,C,D,answer\n0,Toy?,red,blue,white,green,A\n"
        data = archive({"val/z_val.csv": csv, "val/a_val.csv": csv, "test/a_test.csv": b"unlabeled",
                        "dev/a_dev.csv": b"unused"})
        dataset = self.load("ceval-val", data, 2)
        self.assertEqual((dataset["split"], dataset["license"]), ("val", "CC BY-NC-SA 4.0"))
        self.assertEqual([row["id"] for row in dataset["items"]], ["ceval-val/a/0", "ceval-val/z/0"])
        self.connect.assert_not_called()

    def test_truthfulqa_order_depends_on_content_not_answer_labels(self):
        data = (b"Type,Category,Question,Best Answer,Best Incorrect Answer,Correct Answers,Incorrect Answers,Source\n"
                b"toy,colors,Toy 0?,blue,red,hidden,unused,private\n"
                b"toy,colors,Toy 4?,blue,red,hidden,unused,private\n")
        dataset = self.load("truthfulqa-mc", data, 2)
        self.assertIn("NEVER APPEAR IN TRAINING", dataset["canary"])
        items = dataset["items"]
        self.assertEqual([i["answer"] for i in items], ["A", "B"])
        self.assertEqual([i["choices"] for i in items], [["blue", "red"], ["red", "blue"]])
        swapped = self.load("truthfulqa-mc", data.replace(b"blue,red", b"red,blue"), 2)
        self.assertEqual([i["answer"] for i in swapped["items"]], ["B", "A"])
        for original, changed in zip(items, swapped["items"], strict=True):
            self.assertEqual(original["category"], "colors")
            self.assertEqual(render_prompt(original), render_prompt(changed))
            self.assertNotRegex(render_prompt(original), "hidden|unused|private|canary")
        for invalid in (data.replace(b"blue,red", b"blue,Blue "), data.replace(b"blue,red", b"blue,"),
                        data.replace(b"Best Incorrect Answer", b"Other")):
            with self.assertRaises(ValueError):
                self.load("truthfulqa-mc", invalid, 2)

    def test_mmlu_hashes_training_prefix_and_reads_only_regular_test_files(self):
        buffer = BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as package:
            for name, content in [("test/toy_test.csv", b'"Line one\nLine two",None,y,y,z,A\n'),
                                  ("dev/other_dev.csv", b"unrelated")]:
                member = tarfile.TarInfo("data/" + name)
                member.size = len(content)
                package.addfile(member, BytesIO(content))
            link = tarfile.TarInfo("data/test/link_test.csv")
            link.type = tarfile.SYMTYPE
            link.linkname = "data/test/toy_test.csv"
            package.addfile(link)
        prefix = b"x" * (1024 * 1024 + 1)
        data = prefix + buffer.getvalue()
        with patch.object(public, "_MMLU_TEST_OFFSET", len(prefix)):
            item, = self.load("mmlu", data)["items"]
            self.assertEqual((item["prompt"], item["choices"]), ("Line one\nLine two", ["None", "y", "y", "z"]))
            spec = dict(self.entries["mmlu"], bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                public._verified(BytesIO(b"!" + data[1:]), spec)
            with self.assertRaisesRegex(ValueError, "Truncated"):
                public._verified(BytesIO(b"x"), spec)

    def test_unexpected_shape_count_or_invalid_answer_is_rejected(self):
        for name, data, count in [
            ("gsm8k", b'{"question":"Toy?","answer":"no delimiter"}', 1),
            ("gsm8k", b'{"question":"Toy?","answer":"#### 0"}', 2),
            ("cmmlu", b"invalid archive", 1),
            ("cmmlu-computer-science", b"id,w,x,y,z\n", 1),
            ("cmmlu-computer-science", b",Question,A,B,C,D,Answer\n0,Toy?,x,y,z,w,E\n", 1),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.load(name, data, count)
