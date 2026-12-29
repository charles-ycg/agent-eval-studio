# Build and verify 0.5.0

These filenames use the version in `pyproject.toml`. A local build can include [unreleased changes](../CHANGELOG.md#unreleased) while retaining the previous version number. Verify the published artifacts against the checksums on their [GitHub release](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.5.0).

[Install locally](start.md) · [Changes](../CHANGELOG.md) · [License](../LICENSE) · [Source credits](../NOTICE) · [Data and recording provenance](provenance.md) · [CI](../.github/workflows/test.yml)

Use a clean source tree with Python 3.13. The build reads local files. It does not publish anything. Install the build tools in a separate environment.

```sh
python3 -m venv .venv/build
.venv/build/bin/python -m pip install setuptools==84.2.1 wheel==0.48.0 packaging==26.4
.venv/build/bin/python scripts/package.py
(cd dist && shasum -a 256 -c SHA256SUMS-0.5.0.txt)
```

On Linux, `sha256sum -c SHA256SUMS-0.5.0.txt` works in `dist/`. Compare two clean builds under the same Python, build toolchain and compression library. ZIP and tar entry dates use a fixed epoch. File dates in the archives do not indicate a release date. Verify the checksum file through a trusted channel before relying on a downloaded build.

| File | Contents |
| --- | --- |
| `agent-eval-studio-0.5.0-source.zip` | Developer tree with tests, documentation and integration examples |
| `agent_eval_studio-0.5.0.tar.gz` | Python source distribution |
| `agent_eval_studio-0.5.0-py3-none-any.whl` | Offline SDK, CLI, web UI and seven agent examples. This source tree also packages answer and likelihood recordings. |
| `agent-eval-studio-0.5.0.cdx.json` | [CycloneDX 1.6](https://cyclonedx.org/docs/1.6/json/) inventory of the core wheel, with its SHA-256. The core has no runtime Python package dependencies |
| `SHA256SUMS-0.5.0.txt` | Hashes of the four files above |

The inventory covers the wheel. Audit your interpreter, container image and optional integrations separately. The model weights, original Telecom data and third-party SDKs are separate downloads.

## Check before sharing

1. Run the [quality checks](../CONTRIBUTING.md#full-verification--完整验收) and compare fresh builds. Unpack the ZIP in an empty directory. Run both a passing case and a known regression.
2. Inspect the archive members. Exclude personal files, credentials, logs, saved tasks, private data, downloaded models, caches and repository history. Check permission for every contribution, dataset and image.
3. Confirm the package version matches the [change log](../CHANGELOG.md) and [citation](../CITATION.cff). Start [Compose](container.md) on a clean host and verify it is reachable on loopback only.
4. Review the [repository license](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository), [community health checklist](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/about-community-profiles-for-public-repositories), [OpenSSF criteria](https://www.bestpractices.dev/en/criteria/0) and [Open Source Definition](https://opensource.org/osd). Check the private reporting channel, dependency alerts, [push protection](https://docs.github.com/en/code-security/secret-scanning/introduction/about-push-protection) and access rules in the actual repository.
5. Use the verified assets for a release only after approval. The workflow uploads build artifacts to its CI run. Publishing a package, issuing a release and signing the assets are separate actions.

## Repository metadata

GitHub About

> Compare agent teams on the same tasks. Trace regressions through handoffs and tool calls, then measure the extra cost per success.

Repository topics

`agent-evaluation` · `multi-agent` · `evaluation-framework` · `benchmarking` · `llm-evaluation` · `agent-testing` · `observability` · `regression-testing` · `langgraph` · `python`

[Project banner](assets/banner.svg) · [Icon](../agent_eval/ui/logo.svg) · [Recorded walkthrough](assets/walkthrough.gif) · [中文演示](assets/walkthrough-zh.gif)

中文说明见[本地安装](start.md)。请在干净目录构建，逐项核对校验和，检查包内数据、授权和仓库权限。完整源码用 ZIP，离线安装核心工具用 wheel。物料清单只覆盖 wheel，集成示例、Python 解释器及容器基础镜像需另行核验。
