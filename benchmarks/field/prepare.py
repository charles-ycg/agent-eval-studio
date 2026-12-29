"""Prepare two pinned public samples locally. Never execute a patch or a test."""
import argparse
import json
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path

VERIFIED = "030cfd7f2a704c4c0226e7f104c725a3b41230b1d3517f9c915ad7ea5be3fa25"
HOTPOT = "c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6"


def load(path, digest, columns):
    with path.open("rb") as f:
        raw = f.read(27_452_576)  # One byte beyond the larger of the two pinned files.
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Wrong dataset snapshot: {path}. Expected SHA-256 {digest}")
    import pyarrow.parquet as pq

    return pq.ParquetFile(BytesIO(raw)).read(columns=columns, use_threads=False)


def sample(table, field, prefix, expected):
    ids = table[field].to_pylist()
    if len(ids) != expected or len(set(ids)) != expected:
        raise ValueError(f"Expected {expected} distinct {field} values")
    indices = range(expected)
    if field == "id":
        indices = [i for i, label in enumerate(table["answer"].to_pylist()) if label in ("yes", "no")]

    def rank(i):
        return sha256(f"{prefix}\n{ids[i]}".encode()).digest()

    return table.take(sorted(indices, key=rank)[:60]).to_pylist()


def paths(diff):
    # The sampled PRs use simple, unquoted paths with no renames.
    headers = [line for line in diff.splitlines() if line.startswith("diff --git ")]
    names = re.findall(r"(?m)^diff --git a/(\S+) b/(\S+)$", diff)
    if not names or len(names) != len(headers) or any(a != b for a, b in names):
        raise ValueError("Unexpected patch header")
    return list(dict.fromkeys(b for _, b in names))


def prepare(verified, hotpot):
    inputs, gold = [], {}
    prs = load(verified, VERIFIED, ["instance_id", "patch", "test_patch", "FAIL_TO_PASS"])
    for row in sample(prs, "instance_id", "studio-review-v1", 500):
        key = row["instance_id"]
        source = {"patch": paths(row["patch"]), "test_patch": paths(row["test_patch"]),
                  "FAIL_TO_PASS": list(dict.fromkeys(row["FAIL_TO_PASS"]))}
        inputs.append({"suite": "pr", "id": key, "question": "", "source": source})
        gold[key] = {"answer": ",".join(str(len(v)) for v in source.values()), "pages": []}

    qa = load(hotpot, HOTPOT, ["id", "question", "answer", "context", "supporting_facts"])
    for row in sample(qa, "id", "studio-hotpot-v1", 7405):
        key, context = row["id"], row["context"]
        titles = context["title"]
        paragraphs = ["".join(sentences) for sentences in context["sentences"]]
        pages = sorted({titles.index(title) + 1 for title in row["supporting_facts"]["title"]})
        if len(titles) != len(set(titles)) or len(titles) != len(paragraphs) or len(pages) != 2:
            raise ValueError(f"Unexpected supporting documents in {key}")
        inputs.append({"suite": "qa", "id": key, "question": row["question"],
                           "source": {"titles": titles, "paragraphs": paragraphs}})
        gold[key] = {"answer": row["answer"], "pages": pages}
    if len(gold) != 120:
        raise ValueError("Expected 120 distinct tasks")
    return inputs, gold


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verified", type=Path, required=True)
    parser.add_argument("--hotpot", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    targets = [args.out / "inputs.json", args.out / "gold.json"]
    if any(p.exists() or p.is_symlink() for p in targets):
        parser.error("Choose an output directory without inputs.json or gold.json")
    try:
        data = prepare(args.verified, args.hotpot)
        args.out.mkdir(parents=True, exist_ok=True)
        for path, obj in zip(targets, data, strict=True):
            raw = (json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
            with path.open("xb") as dest:
                dest.write(raw)
            print(sha256(raw).hexdigest(), path)
    except ImportError:
        parser.error("Install pyarrow==22.0.0 in the data preparation environment")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
