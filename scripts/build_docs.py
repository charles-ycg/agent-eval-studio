"""Build a versioned, file://-friendly guide from a trusted source checkout."""

import argparse
import posixpath
import re
from html import escape
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LOGO = "agent_eval/ui/logo.svg"
HOME = {"README.md": "index.html", "README_CN.md": "index.zh.html"}
HANDBOOK = ("Handbook", "使用手册", "README.en.md", "项目总览.md")
# Each row has two labels followed by a shared source or an English/Chinese pair.
NAV = (
    ("Getting started", "开始使用"),
    ("Overview", "项目首页", "README.md", "README_CN.md"),
    HANDBOOK,
    ("Install & run", "安装与排错", "docs/start.md"),
    ("Run a sample", "运行示例", "docs/demo.md"),
    ("Workbench", "评测工作台", "docs/workbench.md"),
    ("Playground", "在线调试", "docs/playground.md"),
    ("Prompt library", "提示词库", "docs/prompt-library.md"),
    ("Human review", "人工标注", "docs/annotation.md"),
    ("Evaluate", "评测"),
    ("Evaluate a model", "基模评测", "docs/model-evaluation.md"),
    ("Compare via CLI", "CLI 对比", "docs/cli-compare.md"),
    ("Bundled datasets", "内置数据集", "examples/datasets/README.md"),
    ("Public benchmarks", "公开题集", "docs/model-benchmarks.md"),
    ("SDK & traces", "数据格式", "docs/format.en.md", "docs/format.md"),
    ("Metrics", "评测指标", "docs/metrics.en.md", "docs/metrics.md"),
    ("Team value", "团队增益", "docs/value.md"),
    ("Event lineage", "事件关联", "docs/lineage.md"),
    ("Model APIs", "模型 API", "docs/providers.md"),
    ("Team API example", "多智能体 API 示例", "docs/team-api.md"),
    ("Models & judges", "模型与裁判", "docs/models.md"),
    ("CLI, SDK & HTTP", "接口速查", "docs/reference.md"),
    ("Review a receipt", "核对取件回执", "docs/review.md"),
    ("Share results", "分享汇总", "docs/sharing.md"),
    ("Safe example traces", "构造脱敏样例", "examples/safe-trace.md"),
    ("Integrations", "接入框架"),
    ("LangGraph", "LangGraph", "integrations/langgraph/README.md"),
    ("Parallel pickups", "并行取件", "integrations/langgraph/parallel/README.md"),
    ("AutoGen", "AutoGen", "integrations/autogen/README.md"),
    ("CrewAI", "CrewAI", "integrations/crewai/README.md"),
    ("AgentScope", "AgentScope", "integrations/agentscope/README.md"),
    ("Spring AI", "Spring AI", "integrations/spring-ai/README.md"),
    ("OpenAI Agents SDK", "OpenAI Agents SDK", "integrations/openai_agents/README.md"),
    ("LangGraph Swarm", "LangGraph Swarm", "integrations/swarm/README.md"),
    ("OpenTelemetry", "OpenTelemetry", "integrations/opentelemetry/README.md"),
    ("Experiments", "实验与对照"),
    ("Real agent runs", "真实智能体实验", "benchmarks/field/README.md"),
    ("13 dimensions", "13 维评测", "benchmarks/dimensions/README.md"),
    ("Single vs. team", "单体与团队", "benchmarks/team_model/README.md"),
    ("Handoff experiment", "交接干预实验", "benchmarks/handoff_effect/README.md"),
    ("BIG-Bench Hard", "BIG-Bench Hard", "benchmarks/public_tasks/README.md"),
    ("Qwen on BBH", "Qwen 公开题实验", "benchmarks/public_tasks/study.md"),
    ("Scoreboard", "对照结果", "benchmarks/scoreboard/README.md"),
    ("Agreement", "一致性实验", "benchmarks/agreement/README.md"),
    ("MAST", "MAST", "benchmarks/agreement/MAST.md"),
    ("Routing", "部门分流", "integrations/swarm/order.md"),
    (
        "Handoffs",
        "工单交接",
        "benchmarks/tool_handoff/README.en.md",
        "benchmarks/tool_handoff/README.md",
    ),
    ("Interleaving", "交错调用", "benchmarks/interleaving/README.md"),
    ("Coordination", "协作成本", "benchmarks/coordination/README.md"),
    ("τ²-Bench", "τ²-Bench", "benchmarks/tau2/README.md"),
    ("Performance", "回放性能", "benchmarks/performance/README.md"),
    ("Retries", "超时重试", "examples/retry.md"),
    ("Judge agreement", "裁判一致性", "examples/agreement.md"),
    ("Choosing a tool", "工具选型", "docs/alternatives.md"),
    ("Project", "项目"),
    ("Architecture", "技术架构", "docs/architecture.md"),
    ("Containers", "容器运行", "docs/container.md"),
    ("Data handling", "数据安全", "SECURITY.md"),
    ("Data & credits", "数据来源", "docs/provenance.md"),
    ("Pre-push checks", "推送前检查", "docs/prepush.md"),
    ("Contribute", "参与贡献", "CONTRIBUTING.md"),
    ("Roadmap", "路线图", "ROADMAP.md"),
    ("Changes", "更新记录", "CHANGELOG.md"),
    ("Packaging", "构建发行包", "docs/distribution.md"),
    ("Offline guide", "离线文档站", "docs/site.md"),
)
PAGES = {page for row in NAV for page in row[2:]} | {
    "benchmarks/field/PROTOCOL.md",
    "benchmarks/field/RERUN.md",
    "benchmarks/field/SOURCES.md",
    "benchmarks/tool_handoff/table.md",
    "MAINTAINERS.md",
    "GOVERNANCE.md",
    "CODE_OF_CONDUCT.md",
}
INDEXES = {"tests", "integrations"}
# Never mirror an entire checkout or include unlisted local traces and secrets.
ATTACHMENTS = {
    ".env.example",
    "LICENSE",
    "Dockerfile",
    "NOTICE",
    "CITATION.cff",
    "docs/requirements-site.txt",
    "scripts/pre-push",
    "agent_eval/demo.json",
    "agent_eval/model_demo.json",
    "agent_eval/language_demo.json",
    "agent_eval/datasets/cli-regression.json",
    "agent_eval/datasets/creative-prompts.json",
    "examples/language_sample.json",
    "examples/smollm2.sha256",
    "examples/smollm2-options.json",
    "agent_eval/swarm.json",
    "examples/prompts.json",
    "examples/recorded.json",
    "examples/team-api-qwen25.json",
    "examples/team-api-qwen3.json",
    "agent_eval/team.json",
    "integrations/autogen/sample.json",
    "integrations/autogen/requirements.txt",
    "integrations/crewai/sample.json",
    "benchmarks/public_tasks/results.json",
    "benchmarks/public_tasks/study.json",
    "benchmarks/handoff_effect/study.json",
    "agent_eval/order.json",
    "examples/messages.json",
    "integrations/swarm/models.sha256",
    "integrations/langgraph/parallel/sample.json",
    "integrations/openai_agents/sample.json",
    "integrations/spring-ai/sample.json",
    "benchmarks/performance/measured.json",
    "benchmarks/tau2/results.json",
    "benchmarks/tool_handoff/cases.json",
    "benchmarks/tool_handoff/studio_checks.json",
    "benchmarks/tool_handoff/external.json",
    "benchmarks/tool_handoff/requirements-macos-arm64-py313.txt",
    "benchmarks/field/requirements-langgraph.txt",
    "benchmarks/field/requirements-crewai.txt",
    "benchmarks/field/models4.sha256",
    "benchmarks/field/evidence/SHA256SUMS",
    "benchmarks/field/evidence/references.jsonl",
    "benchmarks/field/evidence/qwen06-langgraph.jsonl",
    "benchmarks/field/evidence/qwen06-crewai.jsonl",
    "benchmarks/field/evidence/qwen06-external.json",
    "benchmarks/field/evidence/qwen4-langgraph.jsonl",
    "benchmarks/field/evidence/qwen4-crewai.jsonl",
    "benchmarks/field/evidence/qwen4-external.json",
}


def destination(name):
    if name in PAGES:
        return HOME.get(name, name.removesuffix(".md") + ".html")
    if name in INDEXES:
        return name + "/index.html"
    if name == LOGO or re.fullmatch(r"docs/assets/[\w.-]+\.(jpg|svg|gif|png)", name):
        return name
    if (
        name in ATTACHMENTS
        or re.fullmatch(
            r"(agent_eval|benchmarks|examples|integrations|tests|scripts)/[\w/-]+(?:\.test)?\.(py|java|cjs)",
            name,
        )
        or re.fullmatch(
            r"\.github/(?:ISSUE_TEMPLATE/\w+\.md|PULL_REQUEST_TEMPLATE\.md|workflows/[\w-]+\.yml)",
            name,
        )
    ):
        return "files/" + name.removeprefix(".") + ".txt"
    raise ValueError(f"Unlisted documentation target: {name}")


def relative(page, target):
    return quote(posixpath.relpath(target, posixpath.dirname(destination(page)) or "."))


class Edition:
    def __init__(self, root, baseline=False):
        self.root = root.resolve()
        project = self.source("pyproject.toml").read_text(encoding="utf-8")
        version = re.search(r'^version = "([\w.+-]+)"$', project, re.M)
        # Older source archives use the original distribution name.
        name = re.search(r'^name = "agent-eval-(?:studio|workbench)"$', project, re.M)
        if not version or not name:
            raise ValueError(f"Expected Agent Eval Studio sources at {root}")
        self.version = version[1]
        self.prefix = "v0.4.0/" if baseline else ""
        if baseline and (self.root.samefile(ROOT) or self.version != "0.4.0"):
            raise ValueError("Use a separate Agent Eval Studio 0.4.0 baseline checkout")
        self.pages = {p for p in PAGES if (self.root / p).is_file()}
        if not {*HOME, *HANDBOOK[2:]} <= self.pages:
            raise ValueError(f"Missing English or Chinese guide at {root}")

    def source(self, name):
        path = self.root / name
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Missing or linked source: {name}")
        return path

    def label(self, zh):
        if self.prefix:
            return ("基线 " if zh else "Baseline ") + self.version
        return ("源码 " if zh else "Source ") + self.version


def rewrite(page, url, image, files, anchors):
    parts = urlsplit(url)
    if not image and parts.scheme in {"https", "http", "mailto"}:
        return url
    path = unquote(parts.path)
    if (
        parts.scheme
        or parts.netloc
        or path.startswith("/")
        or "\\" in path
        or parts.query
    ):
        raise ValueError(f"{page}: expected a relative local target, got {url}")
    target = (
        posixpath.normpath(posixpath.join(posixpath.dirname(page), path))
        if path
        else page
    )
    out = destination(target)
    if image and out != target:
        raise ValueError(f"{page}: invalid illustration {url}")
    if target not in PAGES and target not in INDEXES:
        files.add(target)
    if target in PAGES or parts.fragment:
        anchors.add((page, target, unquote(parts.fragment)))
    return (relative(page, out) if path else "") + (
        "#" + parts.fragment if parts.fragment else ""
    )


def slug(title, ids):
    # Keep both spaces around punctuation, as in “Full verification · 完整验收”.
    base = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") or "section"
    value = base
    i = 0
    while value in ids:
        i += 1
        value = f"{base}-{i}"
    ids.add(value)
    return value


def render(md, edition, page, ids, files, anchors):
    text = edition.source(page).read_text(encoding="utf-8")
    # The site already has a masthead. Keep arbitrary HTML disabled.
    text = re.sub(r'^# <img src="agent_eval/ui/logo.svg" [^>]+> ', "# ", text)
    if page == "benchmarks/tool_handoff/table.md":
        text = "# 工单交接判定明细\n\n" + text
    tokens = md.parse(text)
    title, outline = "", []
    for i, token in enumerate(tokens):
        if token.type == "inline" and tokens[i - 1].type == "paragraph_open":
            named = re.fullmatch(r'<a name="([\w-]+)"></a>', token.content)
            if named:
                tokens[i - 1].attrSet("id", slug(named[1], ids))
                token.children = []
        if token.type == "heading_open":
            label = "".join(
                c.content
                for c in tokens[i + 1].children
                if c.type in ("text", "code_inline", "image")
            )
            anchor = slug(label, ids)
            token.attrSet("id", anchor)
            if token.tag == "h1":
                title = label
            elif token.tag in ("h2", "h3"):
                outline.append(
                    f'<a class="{token.tag}" href="#{quote(anchor)}">{escape(label)}</a>'
                )
        for child in token.children or []:
            if child.type in ("link_open", "image"):
                image = child.type == "image"
                attr = "src" if image else "href"
                child.attrSet(
                    attr, rewrite(page, child.attrGet(attr), image, files, anchors)
                )
    if not title:
        raise ValueError(f"Missing page title: {page}")
    body = md.renderer.render(tokens, md.options, {})
    return title, body, "".join(outline)


def layout(edition, other, page, title, body, outline):
    pair = next((row for row in NAV if len(row) == 4 and page in row[2:]), None)
    zh = (
        page == pair[3]
        if pair
        else bool(re.search(r"[\u4e00-\u9fff]", title.partition("·")[0]))
    )
    lang, menu, toc, skip, switch = (
        (
            "zh-CN",
            "文档导航",
            "本页目录",
            "跳到正文",
            "English" if pair else "English guide",
        )
        if zh
        else (
            "en",
            "Documentation",
            "On this page",
            "Skip to content",
            "中文" if pair else "中文手册",
        )
    )
    alternate = (pair or HANDBOOK)[2 if zh else 3]
    if alternate not in edition.pages:
        alternate = HANDBOOK[2 if zh else 3]
    if page in HOME:
        title = menu
    home = "README_CN.md" if zh else "README.md"
    version_link = ""
    if other:
        target = page if page in other.pages else home
        start = posixpath.dirname(edition.prefix + destination(page)) or "."
        url = quote(posixpath.relpath(other.prefix + destination(target), start))
        version_link = f'<a href="{url}">{other.label(zh)}</a>'
    links = []
    for row in NAV:
        if len(row) == 2:
            links.append(f"<strong>{row[zh]}</strong>")
        else:
            target = row[-1] if zh else row[2]
            if target not in edition.pages:
                continue
            current = ' aria-current="page"' if target == page else ""
            links.append(
                f'<a{current} href="{relative(page, destination(target))}">{escape(row[zh])}</a>'
            )
    nav = "".join(links)
    side = f"<strong>{toc}</strong>{outline}" if outline else ""
    mobile_toc = (
        f"<details><summary>{toc}</summary>{outline}</details>" if outline else ""
    )
    return f"""<!doctype html>
<html lang="{lang}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'self' file: 'unsafe-inline'; base-uri 'none'">
<title>{escape(title)} · Agent Eval Studio · {edition.label(zh)}</title>
<link rel="icon" href="{relative(page, LOGO)}"><link rel="stylesheet" href="{relative(page, "guide.css")}">
</head><body>
<a class="skip" href="#content">{skip}</a>
<header><div><a href="{relative(page, HOME[home])}"><img src="{relative(page, LOGO)}" width="30" height="30" alt="">Agent Eval Studio</a>
<span>{edition.label(zh)}</span>{version_link}<a href="{relative(page, destination(alternate))}">{switch}</a></div></header>
<div class="columns">
<nav class="rail" aria-label="{menu}">{nav}</nav>
<main id="content">
<nav class="compact" aria-label="{menu}"><details><summary>{menu}</summary>{nav}</details>{mobile_toc}</nav>
<article>{body}</article>
</main>
<nav class="outline" aria-label="{toc}">{side}</nav>
</div></body></html>
"""


def code_block(code, language, _attrs):
    """Keep CLI flags intact on narrow screens without changing copied commands."""
    if language != "sh":
        return None
    return re.sub(r"(?<!\S)--?[a-zA-Z][\w-]*", r"<span>\g<0></span>", escape(code))


def build(output, baseline_source=None):
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError(f"Use a new or empty output directory: {output}")
    try:
        from markdown_it import MarkdownIt
    except ModuleNotFoundError as exc:
        raise ValueError(
            "Install the optional packages in docs/requirements-site.txt"
        ) from exc
    md = MarkdownIt("commonmark", {"html": False, "highlight": code_block}).enable(
        "table"
    )
    current = Edition(ROOT)
    baseline = Edition(baseline_source, baseline=True) if baseline_source else None
    content = compile_edition(md, current, baseline)
    if baseline:
        previous = compile_edition(md, baseline, current)
        content.update(
            {baseline.prefix + name: data for name, data in previous.items()}
        )
    for name, data in content.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    print(
        f"Agent Eval Studio {current.version} · {len(current.pages)} articles · {output / 'index.html'}"
    )


def compile_edition(md, edition, other):
    ids = {page: {"content"} for page in edition.pages}
    files, anchors = {LOGO}, set()
    content = {"guide.css": CSS.encode()}
    for page in sorted(edition.pages):
        rendered = render(md, edition, page, ids[page], files, anchors)
        content[destination(page)] = layout(edition, other, page, *rendered).encode()
    for page, target, fragment in sorted(anchors):
        if target not in ids or (fragment and fragment not in ids[target]):
            missing = target + ("#" + fragment if fragment else "")
            raise ValueError(f"{page}: missing target {missing}")
    for name in sorted(files):
        content[destination(name)] = edition.source(name).read_bytes()
    for directory in INDEXES:
        title = "文档引用的测试" if directory == "tests" else "框架接入示例"
        items = "".join(
            f'<li><a href="{relative(directory, destination(name))}">{escape(name)}</a></li>'
            for name in sorted(files | edition.pages)
            if name.startswith(directory + "/")
        )
        content[destination(directory)] = layout(
            edition, other, directory, title, f"<h1>{title}</h1><ul>{items}</ul>", ""
        ).encode()
    return content


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/docs"),
        help="New or empty directory",
    )
    parser.add_argument(
        "--baseline-source", type=Path, help="Separate 0.4.0 baseline source tree"
    )
    args = parser.parse_args()
    try:
        build(args.output, args.baseline_source)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


CSS = """
* {box-sizing:border-box}
:root {--ink:#142043;--text:#354362;--muted:#586682;--link:#3344b8;--border:#dce2ef;--tint:#eef1ff;--paper:#fff;--wash:#f6f8fc}
body {margin:0;background:var(--paper);color:var(--text);font:16px/1.75 system-ui,"PingFang SC","Microsoft YaHei",sans-serif}
a {color:var(--link);text-underline-offset:.2em;text-decoration-thickness:1px}
a:hover {text-decoration-thickness:2px}
:focus-visible {outline:3px solid var(--link);outline-offset:3px}
.skip {position:absolute;top:-100px;padding:.5rem;background:var(--paper);z-index:2}
.skip:focus {top:0}
header {position:sticky;top:0;z-index:1;background:var(--paper);border-bottom:1px solid var(--border)}
header div,.columns {max-width:1460px;margin:auto;padding:0 clamp(18px,4vw,64px)}
header div,header a {display:flex;align-items:center;gap:12px}
header div {min-height:66px;flex-wrap:wrap;padding-block:8px}
header a {color:var(--ink);font-weight:720;text-decoration:none;letter-spacing:-.03em}
header a:not(:first-child) {color:var(--link);font-weight:600;font-size:14px;letter-spacing:0}
header span {margin-right:auto;color:var(--muted);background:var(--wash);border:1px solid var(--border);border-radius:6px;padding:3px 7px;font:12px ui-monospace,monospace}
.columns {display:grid;grid-template-columns:210px minmax(0,1fr) 192px;gap:clamp(20px,3vw,48px)}
.rail,.outline {position:sticky;top:67px;align-self:start;max-height:calc(100vh - 67px);overflow:auto;padding:34px 0;scrollbar-width:thin}
.rail {border-right:1px solid var(--border);padding-right:15px}
nav {font-size:14px;line-height:1.45}
nav strong {display:block;color:var(--ink);font-size:12px;letter-spacing:.075em;text-transform:uppercase;margin:24px 0 8px;padding:0 10px}
nav strong:first-child {margin-top:0}
nav a {display:block;padding:6px 10px;border-radius:6px;text-decoration:none;color:var(--muted)}
nav a:hover {color:var(--ink);background:var(--wash)}
nav [aria-current] {color:var(--link);background:var(--tint);font-weight:650}
.outline {font-size:13px}
.outline a {border-left:2px solid var(--border);border-radius:0}
.outline a:hover {border-color:var(--link)}
.h3 {padding-left:24px}
.compact {display:none}
main {min-width:0;padding:40px 0 88px;overflow-wrap:anywhere}
[id] {scroll-margin-top:98px}
h1,h2,h3,h4,strong {color:var(--ink)}
h1,h2,h3,h4 {line-height:1.32;letter-spacing:-.025em}
h1 {font-size:clamp(30px,3.3vw,42px);margin:0 0 20px}
h2 {font-size:25px;border-top:1px solid var(--border);padding-top:26px;margin:44px 0 16px}
h3 {font-size:20px;margin:32px 0 14px}
:target:is(h1,h2,h3,h4) {color:var(--link)}
article p,article ul,article ol {margin:0 0 18px}
article li+li {margin-top:7px}
article ul,article ol {padding-inline-start:1.4em}
blockquote {border-left:3px solid var(--link);margin:20px 0;padding:12px 18px;background:var(--wash)}
blockquote :last-child {margin-bottom:0}
article img {display:block;max-width:100%;height:auto;border-radius:8px}
code {font:.89em/1.6 ui-monospace,SFMono-Regular,Consolas,monospace;background:var(--tint);border-radius:4px;padding:.12em .28em}
pre {background:#141c38;color:#edf2ff;padding:18px 20px;overflow:auto;margin:20px 0 24px;border-radius:10px;tab-size:4}
pre code {background:none;padding:0}
table {display:block;overflow:auto;border-collapse:collapse;font-size:14px;line-height:1.6;margin:22px 0 26px}
td,th {padding:10px 13px;vertical-align:top;text-align:left;border:1px solid var(--border);min-width:7em;overflow-wrap:break-word}
th {background:var(--wash);color:var(--ink);font-weight:650}
tbody tr:hover {background:var(--wash)}
@media(max-width:1120px) {
  .columns {grid-template-columns:200px minmax(0,1fr)}
  .outline,.compact details:first-child {display:none}
  .compact {display:block}
  details {border:1px solid var(--border);border-radius:8px;margin-bottom:16px;padding:10px}
  summary {cursor:pointer;color:var(--link);font-weight:600}
}
@media(max-width:800px) {
  .columns,.compact details:first-child {display:block}
  .rail {display:none}
  main {padding-top:20px}
  header div,header a {gap:7px}
  header a,header a:not(:first-child) {font-size:14px}
  header img {width:24px;height:24px}
  header span {font-size:11px;padding:2px 4px}
  .compact {display:flex;flex-wrap:wrap;gap:8px;margin-bottom:20px}
  h2 {margin-top:28px;padding-top:20px}
  pre {padding:14px}
  pre code.language-sh {display:block;white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;text-wrap:balance}
  pre code.language-sh span {white-space:nowrap}
  details {flex:1 1 auto;margin:0}
  details[open] {flex-basis:100%}
}
@media(prefers-color-scheme:dark) {
  :root {color-scheme:dark;--ink:#edf1ff;--text:#ccd4e9;--muted:#afbdd7;--link:#a6b6ff;--border:#333e59;--tint:#26345d;--paper:#10172a;--wash:#19223a}
}
@media print {
  header,nav {display:none!important}
  .columns {display:block}
  pre {white-space:pre-wrap}
  pre,code {color:black;background:white}
  table {overflow:visible;font-size:10px}
  td,th {min-width:0;overflow-wrap:anywhere}
}
"""

if __name__ == "__main__":
    main()
