# Build and verify 0.6.0

Agent Eval Studio now builds the Python distribution `agent-eval-workbench`. The import remains `agent_eval` and the command remains `agent-eval`. Install in a new virtual environment to keep these separate from the unrelated `agent-eval-studio` project on PyPI. Download [0.6.0 on GitHub](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.6.0) or build from source. The [v0.5.0 GitHub release](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.5.0) has its own checksums and uses the old filenames.

[Install locally](start.md) · [Changes](../CHANGELOG.md) · [License](../LICENSE) · [Source credits](../NOTICE) · [Data and recording provenance](provenance.md) · [CI](../.github/workflows/test.yml)

Use a clean source tree with Python 3.13. The build reads local files. It does not publish anything. Install the build tools in a separate environment.

```sh
python3 -m venv .venv/build
.venv/build/bin/python -m pip install setuptools==84.2.1 wheel==0.48.0 packaging==26.4
.venv/build/bin/python scripts/package.py
(cd dist && shasum -a 256 -c SHA256SUMS-0.6.0.txt)
```

On Linux, `sha256sum -c SHA256SUMS-0.6.0.txt` works in `dist/`. Compare two clean builds under the same Python, build toolchain and compression library. ZIP and tar entry dates use a fixed epoch. File dates in the archives do not indicate a release date. Verify the checksum file through a trusted channel before relying on a downloaded build.

| File | Contents |
| --- | --- |
| `agent-eval-studio-0.6.0-source.zip` | Developer tree with tests, documentation and integration examples |
| `agent_eval_workbench-0.6.0.tar.gz` | Python source distribution with the project README and the package description |
| `agent_eval_workbench-0.6.0-py3-none-any.whl` | Offline SDK, CLI, workbench, agent examples, recorded model answers and likelihoods |
| `agent-eval-workbench-0.6.0.cdx.json` | [CycloneDX 1.6](https://cyclonedx.org/docs/1.6/json/) inventory of the core wheel and its SHA-256. The core has no runtime Python package dependencies |
| `SHA256SUMS-0.6.0.txt` | Hashes of the four files above |

The inventory covers the wheel. Audit your interpreter, container image and optional integrations separately. The model weights, original Telecom data and third-party SDKs are separate downloads.

The package page uses `PYPI.md` with absolute links. The repository and documentation site use `README.md`. Check both before sharing. If you publish to PyPI, select just the `.whl` and `.tar.gz` above. The developer ZIP, inventory and checksum file are for the GitHub release.

## Check before sharing

1. Run the [quality checks](../CONTRIBUTING.md#full-verification--完整验收) and compare fresh builds. Unpack the ZIP in an empty directory. Run both a passing case and a known regression.
2. Inspect the archive members. Exclude personal files, credentials, logs, saved tasks, private data, downloaded models, caches and repository history. Check permission for every contribution, dataset and image.
3. Confirm the package version matches the [change log](../CHANGELOG.md) and [citation](../CITATION.cff). Start [Compose](container.md) on a clean host and verify it is reachable on loopback only.
4. Review the [repository license](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository), [community health checklist](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/about-community-profiles-for-public-repositories), [OpenSSF criteria](https://www.bestpractices.dev/en/criteria/0) and [Open Source Definition](https://opensource.org/osd). Check the private reporting channel, dependency alerts, [push protection](https://docs.github.com/en/code-security/secret-scanning/introduction/about-push-protection) and access rules in the actual repository.
5. Use the verified assets for a release only after approval. The workflow uploads build artifacts to its CI run. Publishing a package, issuing a release and signing the assets are separate actions.

## Publish a verified build

The [PyPI workflow](../.github/workflows/pypi.yml) runs only when a maintainer requests it. A push or merge never uploads a package to PyPI.

1. In the GitHub repository, create the `pypi` environment and restrict it to `main`. On PyPI, register, verify your email and enable two-factor authentication.
2. [Set up a pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) for `agent-eval-workbench`. Enter owner `charles-ycg`, repository `agent-eval-studio`, workflow `pypi.yml`, environment `pypi`. This does not reserve the project name.
3. Wait for a successful push build on `main`. In Actions, choose **Publish to PyPI**, select `main`, enter the version and the current 40-character commit SHA. Verify both before running it. The workflow checks the previous build's checksums, names and metadata. Only the upload job requests a short-lived publishing identity.
4. Check the version, wheel and source hashes on PyPI and verify installation in a new environment before announcing availability.

## Repository metadata

GitHub About

> Compare agent teams on the same tasks. Trace regressions through handoffs and tool calls, then measure the extra cost per success.

Repository topics

`agent-evaluation` · `multi-agent` · `evaluation-framework` · `benchmarking` · `llm-evaluation` · `agent-testing` · `observability` · `regression-testing` · `langgraph` · `python`

[Project banner](assets/banner.svg) · [Icon](../agent_eval/ui/logo.svg) · [Recorded walkthrough](assets/walkthrough.gif) · [中文演示](assets/walkthrough-zh.gif)

中文说明见[本地安装](start.md)。请在干净目录构建，逐项核对校验和，检查包内数据、授权和仓库权限。完整源码用 ZIP，离线安装核心工具用 wheel。物料清单只覆盖 wheel，集成示例、Python 解释器及容器基础镜像需另行核验。
