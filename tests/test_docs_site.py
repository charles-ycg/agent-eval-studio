"""Offline navigation contracts. Only the end-to-end render needs Markdown packages."""

import sys
import unittest
from html.parser import HTMLParser
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

from scripts import build_docs as site


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids = []
        self.links = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "iframe", "object"}:
            raise AssertionError(f"Unexpected embedded resource: {tag}")
        if "id" in attrs:
            self.ids.append(attrs["id"])
        for key in ("href", "src"):
            if key in attrs:
                self.links.append((tag, attrs[key]))


class DocsSiteTests(unittest.TestCase):
    def test_architecture_diagrams_are_local_accessible_and_in_sync(self):
        guide = (site.ROOT / "docs/architecture.md").read_text(encoding="utf-8")
        for lang, name in (("en", "README.md"), ("zh", "README_CN.md")):
            readme = (site.ROOT / name).read_text(encoding="utf-8")
            for kind in ("architecture", "runtime"):
                asset = f"assets/{kind}-{lang}.svg"
                with self.subTest(asset=asset):
                    self.assertIn(f"]({asset})", guide)
                    svg = ElementTree.parse(site.ROOT / "docs" / asset).getroot()
                    self.assertEqual(svg.get("role"), "img")
                    self.assertTrue(svg.get("aria-labelledby"))
                    for label in svg.get("aria-labelledby").split():
                        self.assertTrue(svg.findtext(f".//*[@id='{label}']"))
                    for element in svg.iter():
                        self.assertNotIn(
                            element.tag.split("}")[-1], ("script", "foreignObject")
                        )
                        self.assertFalse(
                            any(k.endswith("href") for k in element.attrib)
                        )
                    if kind == "architecture":
                        self.assertIn(f"](docs/{asset})", readme)
                        layers = [g.get("id") for g in svg.iterfind(".//{*}g[@id]")]
                        self.assertEqual(
                            layers,
                            ["model", "agent", "multi-agent", "production", "engine"],
                        )

    def test_heading_ids_and_source_links(self):
        ids = set()
        self.assertEqual(
            site.slug("Full verification · 完整验收", ids),
            "full-verification--完整验收",
        )
        self.assertEqual(site.slug("一、开始", ids), "一开始")
        self.assertEqual(site.slug("一、开始", ids), "一开始-1")
        files, anchors = set(), set()
        link = site.rewrite(
            "docs/format.md", "../项目总览.md#python-sdk", False, files, anchors
        )
        self.assertEqual(unquote(link), "../项目总览.html#python-sdk")
        self.assertEqual(anchors, {("docs/format.md", "项目总览.md", "python-sdk")})
        self.assertEqual(
            site.rewrite("README.md", "docs/assets/status.svg", True, files, anchors),
            "docs/assets/status.svg",
        )
        self.assertEqual(files, {"docs/assets/status.svg"})

    def test_markdown_free_navigation(self):
        edition = site.Edition(site.ROOT)
        for page, target, menu in [
            ("README.md", "index.zh.html", "Documentation"),
            ("README_CN.md", "index.html", "文档导航"),
            ("docs/metrics.md", "metrics.en.html", "文档导航"),
            ("docs/format.en.md", "format.html", "Documentation"),
        ]:
            with self.subTest(page=page):
                shell = site.layout(edition, None, page, "Guide", "", "")
                self.assertIn(f'aria-label="{menu}"', shell)
                self.assertIn(("a", target), Page(shell).links)
                self.assertIn(edition.version, shell)
                self.assertNotIn("v0.4.0/", shell)

    def test_workbench_guides_in_both_menus(self):
        edition = site.Edition(site.ROOT)
        for page, zh in [("README.md", False), ("README_CN.md", True)]:
            shell = site.layout(edition, None, page, "Guide", "", "")
            for target, en_label, zh_label in [
                ("docs/workbench.html", "Workbench", "评测工作台"),
                ("docs/playground.html", "Playground", "在线调试"),
                ("docs/prompt-library.html", "Prompt library", "提示词库"),
                ("docs/annotation.html", "Human review", "人工标注"),
                ("docs/cli-compare.html", "Compare via CLI", "CLI 对比"),
                ("examples/datasets/README.html", "Bundled datasets", "内置数据集"),
            ]:
                with self.subTest(page=page, target=target):
                    label = zh_label if zh else en_label
                    self.assertIn(f'href="{target}">{label}</a>', shell)

    def test_reject_remote_images_and_unlisted_files(self):
        for url, image in [
            ("https://example.org/count.gif", True),
            ("//example.org/a", True),
            ("../README.md", False),
            ("file:///tmp/data", False),
            ("/README.md", False),
            ("agent_eval/%2e%2e/.env", False),
            ("examples/my-recording.json", False),
            ("agent_eval/datasets/private.json", False),
            ("examples/datasets/private.json", False),
            ("agent_eval/judge.py", True),
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                site.rewrite("README.md", url, image, set(), set())

    def test_existing_output_is_preserved_and_optional_install_is_explicit(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            with (
                patch.dict(sys.modules, {"markdown_it": None}),
                self.assertRaisesRegex(ValueError, "requirements-site.txt"),
            ):
                site.build(output)
            path = output / "index.html"
            path.write_bytes(b"existing")
            with self.assertRaisesRegex(ValueError, "empty"):
                site.build(output)
            self.assertEqual(path.read_bytes(), b"existing")

    def test_distribution_names_match_current_and_historical_guides(self):
        for name in ("agent-eval-studio", "agent-eval-workbench", "unrelated"):
            with self.subTest(name=name), TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "pyproject.toml").write_text(
                    f'name = "{name}"\nversion = "0.6.0"\n', encoding="utf-8"
                )
                for filename in {*site.HOME, *site.HANDBOOK[2:]}:
                    page = root / filename
                    page.parent.mkdir(parents=True, exist_ok=True)
                    page.touch()
                if name == "unrelated":
                    with self.assertRaisesRegex(ValueError, "Expected Agent Eval Studio"):
                        site.Edition(root)
                else:
                    self.assertEqual(site.Edition(root).version, "0.6.0")

    def test_baseline_must_be_a_separate_versioned_checkout(self):
        with self.assertRaisesRegex(ValueError, "separate"):
            site.Edition(site.ROOT, baseline=True)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pyproject.toml").write_text(
                'name = "agent-eval-studio"\nversion = "0.5.0"\n', encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "0.4.0"):
                site.Edition(root, baseline=True)

    @unittest.skipUnless(
        find_spec("markdown_it"), "Install docs/requirements-site.txt for rendering"
    )
    def test_every_rendered_link_and_both_versions_offline(self):
        with TemporaryDirectory() as directory:
            baseline = Path(directory) / "baseline"
            output = Path(directory) / "site"
            (baseline / site.LOGO).parent.mkdir(parents=True)
            (baseline / site.LOGO).write_bytes((site.ROOT / site.LOGO).read_bytes())
            (baseline / "pyproject.toml").write_text(
                'name = "agent-eval-studio"\nversion = "0.4.0"\n', encoding="utf-8"
            )
            for name in ("README.md", "README_CN.md", "README.en.md", "项目总览.md"):
                (baseline / name).write_text("# Baseline fixture\n", encoding="utf-8")
            with patch("socket.socket", side_effect=AssertionError("Network request")):
                site.build(output, baseline)
            html = {
                p.resolve(): p.read_text(encoding="utf-8")
                for p in output.rglob("*.html")
            }
            self.assertIn('lang="zh-CN"', html[(output / "index.zh.html").resolve()])
            self.assertIn('lang="en"', html[(output / "index.html").resolve()])
            self.assertIn(
                'id="八种检查规则"', html[(output / "docs/format.html").resolve()]
            )
            self.assertIn(
                'href="v0.4.0/index.zh.html"',
                html[(output / "index.zh.html").resolve()],
            )
            self.assertIn(
                'href="../index.zh.html"',
                html[(output / "v0.4.0/index.zh.html").resolve()],
            )
            self.assertIn(
                'id="最小输入"', html[(output / "docs/format.html").resolve()]
            )
            self.assertIn(
                'href="../v0.4.0/index.html"',
                html[(output / "docs/site.html").resolve()],
            )
            self.assertIn(
                "Baseline fixture", html[(output / "v0.4.0/index.html").resolve()]
            )
            self.assertNotIn(
                "Baseline fixture", html[(output / "index.html").resolve()]
            )
            for name in (
                "agent_eval/datasets/cli-regression.json",
                "agent_eval/datasets/creative-prompts.json",
                "examples/cli_compare.py",
            ):
                self.assertEqual(
                    (output / "files" / (name + ".txt")).read_bytes(),
                    (site.ROOT / name).read_bytes(),
                )
            pages = {p: Page(body) for p, body in html.items()}
            for path, document in pages.items():
                self.assertEqual(len(document.ids), len(set(document.ids)), path)
                for tag, href in document.links:
                    url = urlsplit(href)
                    if tag == "a" and url.scheme in {"http", "https", "mailto"}:
                        continue
                    self.assertFalse(url.scheme or url.netloc, (path, href))
                    target = (
                        (path.parent / unquote(url.path)).resolve()
                        if url.path
                        else path
                    )
                    self.assertTrue(
                        target.is_relative_to(output.resolve()), (path, href)
                    )
                    self.assertTrue(target.is_file(), (path, href))
                    if url.fragment:
                        self.assertIn(
                            unquote(url.fragment), pages[target].ids, (path, href)
                        )
