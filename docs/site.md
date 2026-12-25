# Offline documentation · 离线文档站

[English guide](../README.en.md) · [中文手册](../项目总览.md) · [First case · 运行首例](start.md)

Open `index.html` for English or `index.zh.html` for Chinese in a built copy.
The guide works from disk. Keep the directory together when moving it.
You can also read the Markdown files directly in a source checkout.

已有构建产物时，打开 `index.zh.html` 进入中文首页，打开 `index.html` 进入英文首页。
移动站点时请保留整个目录。也可以在源码中直接阅读 Markdown。

## Build from source · 从源码构建

Start in the directory containing `pyproject.toml` with Python 3.10+.
Only the documentation build needs the [pinned Markdown packages](requirements-site.txt).
For an offline machine, first prepare the two wheels on a connected machine and copy
`build/docs-wheels/` to the same location in the offline checkout.

在包含 `pyproject.toml` 的目录运行，使用 Python 3.10 或更高版本。评测框架运行时无需文档依赖。
离线构建前，先在联网机器下载两个依赖包，再将 `build/docs-wheels/` 复制到离线机器的相同位置。

```sh
python3 -m pip download --only-binary=:all: -r docs/requirements-site.txt -d build/docs-wheels
```

Run the following commands offline. On Windows use `py -3` and
`.venv\Scripts\python.exe`. Pick a new or empty output directory for each build.

以下步骤可以断网执行。Windows 使用 `py -3` 和 `.venv\Scripts\python.exe`。
每次构建请选择新的或空的输出目录，避免混入旧版页面。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links build/docs-wheels -r docs/requirements-site.txt
.venv/bin/python scripts/build_docs.py --output reports/docs
.venv/bin/python -m unittest tests.test_docs_site
```

## Check the guide · 检查站点

Open `reports/docs/index.html` and follow **SDK & traces** to
[Import an existing trace](format.en.md#import-an-existing-trace).
Switch languages on a paired guide to read the corresponding page.
On a single-language page the alternate link opens the other handbook.
Use the page outline to jump to a section.

打开 `reports/docs/index.zh.html`，通过「数据格式」进入[最小输入](format.md#最小输入)。
有对应译文时，页首的语言链接直接切换页面。单语页面会转到另一语言的手册。
窄屏可展开「文档导航」和「本页目录」。

The build checks local destinations and section links. It includes referenced source
files, sample data and illustrations. Use a trusted, clean checkout. Mermaid blocks
remain readable as text. External references need a network connection when opened.
The workbench links require a separately running [local server](start.md).

构建时会检查本地目标与章节锚点。站点包含文档引用的源码、样本和图片，请使用可信的干净源码。
Mermaid 图保留为文本。打开外部参考链接时需要联网。工作台链接需要先[启动本地服务](start.md)。

## Compare versions · 切换版本

If you have a separate **0.4.0 baseline** checkout, pass its root to the same
builder. The example assumes it is next to the current checkout. Check that
you selected the intended revision. A version string alone cannot identify a commit.

若已有独立的 **0.4.0 基线**源码，将其根目录传给同一构建脚本。示例假定两份源码位于同一级目录。
请先核对源码版本对应的提交，同一版本号下可能存在多次修改。

```sh
.venv/bin/python scripts/build_docs.py --output reports/docs-compare --baseline-source ../studio-0.4.0
```

Open `reports/docs-compare/index.html`. The header links **Current** and **Baseline**.
The baseline has its own pages and assets under `v0.4.0/`. If a page is missing in
the other version, its home page opens. A single-source build shows only the current
version. The builder does not fetch releases.

打开 `reports/docs-compare/index.zh.html`，通过页首的「当前版本」和「基线」切换。
基线的文档和图片存放在 `v0.4.0/`。另一版本没有同名文章时会打开该语言的首页。
只提供一份源码时仅显示当前版本。构建脚本不会下载发行包。
