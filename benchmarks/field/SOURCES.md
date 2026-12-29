# Rebuild the 120 field tasks

The [review protocol](PROTOCOL.md) uses 60 change reviews and 60 original yes/no questions. Give the agents only `inputs.json`. Keep `gold.json` separate for scoring.

## Prepare the files

From the repository root, use Python 3.13 and a fresh directory. The two public snapshots total 34 MB. [prepare.py](prepare.py) checks each SHA-256 before parsing, runs offline and refuses to overwrite either output.

```sh
mkdir -p runs
work=$(mktemp -d runs/field.XXXXXX)
python3.13 -m venv "$work/env"
"$work/env/bin/python" -m pip install --only-binary=:all: pyarrow==22.0.0

hf=https://huggingface.co/datasets
pr=SWE-bench/SWE-bench_Verified/resolve/78f471bf655a3137b2e8a75af1501690ec009ec3
qa=hotpotqa/hotpot_qa/resolve/1908d6afbbead072334abe2965f91bd2709910ab
curl -fsSL "$hf/$pr/data/test-00000-of-00001.parquet" -o "$work/verified.parquet"
curl -fsSL "$hf/$qa/distractor/validation-00000-of-00001.parquet" -o "$work/hotpot.parquet"
"$work/env/bin/python" -IB benchmarks/field/prepare.py \
  --verified "$work/verified.parquet" --hotpot "$work/hotpot.parquet" --out "$work/prepared"
```

| File under `$work` | SHA-256 |
| --- | --- |
| `verified.parquet` | `030cfd7f2a704c4c0226e7f104c725a3b41230b1d3517f9c915ad7ea5be3fa25` |
| `hotpot.parquet` | `c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6` |
| `prepared/inputs.json` | `5d726f76ae5ca0128df103a50122f4e3eb767abd0d38a569bcec82fa4f084d21` |
| `prepared/gold.json` | `9dbfd169dc33b382680d33f3f14cc60c9a26cf9eb6b03d6257012fd269199018` |

## Sources and limits

- **[SWE-bench Verified](https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified)**. We sample 60 of 500 [human-validated](https://openai.com/index/introducing-swe-bench-verified/) GitHub cases and count distinct non-test patch paths, test patch paths and fail-to-pass test IDs. This measures metadata review. No patch is applied or tested. The [SWE-bench software](https://github.com/SWE-bench/SWE-bench) uses MIT. The pinned dataset card gives no separate license for the collected issues and patches. Keep that source material local.
- **[HotpotQA](https://hotpotqa.github.io/)** by [Yang et al. (2018)](https://aclanthology.org/D18-1259/), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Of 7,405 distractor validation questions, 458 have a literal `yes` or `no` answer. We keep the selected questions unchanged, join each article's sentences and map supporting facts to one-based article numbers. Scores cover this subset and article-level evidence. The official evaluation uses sentence-level evidence. Credit the authors, link the license, identify changes and share adaptations under the same terms.

Keep both downloads and the prepared files out of releases. Share only IDs, counts, short answers, page numbers, hashes, usage and scores. Check the original licenses before redistributing any source material.
