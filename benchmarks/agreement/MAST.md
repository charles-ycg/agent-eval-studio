# Why we kept MAST separate

The [MAST authors](https://github.com/multi-agent-systems-failure-taxonomy/MAST) identify `MAD_human_labelled_dataset.json` as their human-labelled file. The [dataset card](https://huggingface.co/datasets/mcemri/MAST-Data) describes a three-annotator study and separate taxonomy revisions. The [paper](https://arxiv.org/html/2503.13657v3#S3.SS2) describes independent review followed by discussion. The release does not establish which stage every saved column represents.

The paper mentions 21 human-annotated traces. The pinned file has **19 records, 18 distinct trace texts and 8 distinct annotation blocks**. This matches the structural concern in [upstream issue 16](https://github.com/multi-agent-systems-failure-taxonomy/MAST/issues/16). We cannot infer the cause. We kept the rounds separate and excluded this file from the [human and judge comparison](README.md).

| Round as recorded | Records | Modes per record | Distinct annotation blocks | Missing labels |
| --- | ---: | ---: | ---: | ---: |
| Round 1 | 5 | 18 | 2 | 0 |
| Round 2 | 5 | 17 | 2 | 0 |
| Round 3 | 5 | 17 | 2 | 0 |
| Generlazability | 4 | 14 | 2 | 2 |

Both missing labels are bare `NaN` in `annotator_3`. The diagnostic below counts them as missing. It never fills them with a negative decision or passes the source through Studio's strict JSON reader. The same numeric code can change meaning across rounds. Estimating independent reviewer reliability from these repeated blocks or pooling them to recreate the paper’s κ would require further evidence.

## Check the file structure

Derived counts from [MAST-Data](https://huggingface.co/datasets/mcemri/MAST-Data/tree/95118ac951421753cf1deb87ddea3b01e693c41b) by Mert Cemri et al., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Only counts and a file fingerprint are included here. The following optional check downloads the original file to an ignored directory.

```sh
mkdir -p runs/agreement
curl -fL https://huggingface.co/datasets/mcemri/MAST-Data/resolve/95118ac951421753cf1deb87ddea3b01e693c41b/MAD_human_labelled_dataset.json -o runs/agreement/mast.json
python3 - <<'PY'
import hashlib, json
from pathlib import Path

data = Path("runs/agreement/mast.json").read_bytes()
if hashlib.sha256(data).hexdigest() != "30a0c4075078e9a1b8c39bc608d2b5156cc64c6bda1f6fd262786eb81ff4a286":
    raise SystemExit("SHA-256 mismatch")
rows = json.loads(data, parse_constant={"NaN": None}.__getitem__)
print(len(rows), len({row["trace"] for row in rows}))
for name in dict.fromkeys(row["round"] for row in rows):
    blocks = [row["annotations"] for row in rows if row["round"] == name]
    missing = sum(item["annotator_3"] is None for block in blocks for item in block)
    print(name, len(blocks), set(map(len, blocks)), len({json.dumps(b, sort_keys=True) for b in blocks}), missing)
PY
```

中文指引请见[主报告](README.md#中文指引)。该版本的 19 条记录只有 8 组不同的完整标注，跨轮编号含义会变，第三列有两项缺失。这里仅核查文件结构，未将它们用于推算真人盲标一致率。
