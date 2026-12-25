"""Exercise the hook with a local bare remote and an ordinary text marker."""

import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

HOOK = Path(__file__).resolve().parents[1] / "scripts/pre-push"
MARKER = "ORCHARD_DEMO"


@unittest.skipUnless(os.name == "posix" and shutil.which("git"), "requires POSIX Git")
class PrePushTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.env = {
            "HOME": folder.name,
            "PATH": os.environ["PATH"],
            "TMPDIR": folder.name,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "file",
            "GIT_AUTHOR_NAME": "Example",
            "GIT_COMMITTER_NAME": "Example",
            "GIT_AUTHOR_EMAIL": "example@example.invalid",
            "GIT_COMMITTER_EMAIL": "example@example.invalid",
            "GITLEAKS_CONFIG_TOML": f'[[rules]]\nid="fruit"\nregex="{MARKER}"',
        }
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", "remote.git")
        hook = self.root / ".git/hooks/pre-push"
        hook.parent.mkdir(exist_ok=True)
        shutil.copyfile(HOOK, hook)
        hook.chmod(0o755)
        self.file = self.root / "fruit.txt"
        self.commit("pear")

    def git(self, *args, blocked=None):
        result = subprocess.run(
            ["git", *args], cwd=self.root, env=self.env, text=True, capture_output=True
        )
        self.assertNotIn(MARKER, result.stdout + result.stderr)
        if blocked:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Push blocked: " + blocked, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, value):
        self.file.write_text(value + "\n", encoding="utf-8")
        self.git("add", "fruit.txt")
        self.git("commit", "-qm", "update")

    def test_deletion_missing_tool_and_scan_error(self):
        tools = self.root / "tools"
        tools.mkdir()
        (tools / "git").symlink_to(shutil.which("git"))
        self.env["PATH"] = str(tools)
        tip = self.git("rev-parse", "HEAD")
        zeros = "0" * len(tip)

        def run(update):
            return subprocess.run(
                [sys.executable, HOOK], input=update, cwd=self.root, env=self.env,
                text=True, capture_output=True,
            )

        self.assertEqual(run(f"(delete) {zeros} refs/heads/drop {tip}\n").returncode, 0)
        update = f"HEAD {tip} refs/heads/main {zeros}\n"
        self.assertNotEqual(run(update).returncode, 0)
        stub = tools / "gitleaks"
        stub.write_text(f"#!/bin/sh\necho {MARKER} >&2\n", encoding="utf-8")
        stub.chmod(0o755)
        result = run(update)
        self.assertIn("scan failed", result.stderr)
        self.assertNotIn(MARKER, result.stdout + result.stderr)
        self.assertNotEqual(result.returncode, 0)

    @unittest.skipUnless(shutil.which("gitleaks"), "requires Gitleaks")
    def test_outgoing_snapshot_and_removed_marker_in_history(self):
        clean = self.git("rev-parse", "HEAD")
        self.file.write_text(MARKER, encoding="utf-8")
        self.git("push", "remote.git", "main")
        self.commit(MARKER)
        self.file.write_text("apple", encoding="utf-8")
        self.git("push", "remote.git", "main", blocked="possible secret")
        self.commit("apple")
        self.git("push", "remote.git", "main", blocked="possible secret")
        self.git("push", "remote.git", "HEAD:refs/heads/new", blocked="possible secret")
        self.assertEqual(self.git("--git-dir=remote.git", "rev-parse", "main"), clean)

    @unittest.skipUnless(shutil.which("gitleaks"), "requires Gitleaks")
    def test_snapshot_matches_across_two_commits(self):
        self.env["GITLEAKS_CONFIG_TOML"] = "[[rules]]\nid='fruit'\nregex='pear\\napple'"
        self.commit("pear\napple")
        self.git("push", "remote.git", "main", blocked="possible secret")

    @unittest.skipUnless(shutil.which("gitleaks"), "requires Gitleaks")
    def test_tags_and_multiple_updates(self):
        self.git("tag", "-a", "v1", "-m", "sample")
        self.git("push", "remote.git", "v1")
        self.git("push", "remote.git", ":refs/tags/v1")
        self.git("tag", "tree", "HEAD^{tree}")
        self.git("push", "remote.git", "tree", blocked="cannot resolve a commit")
        self.commit(MARKER)
        self.git("tag", "v2")
        self.git("push", "remote.git", "v1", "v2", blocked="possible secret")
        self.assertEqual(self.git("--git-dir=remote.git", "tag"), "")
