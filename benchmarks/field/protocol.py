"""Shared wire format for offline evidence and real runs. No SDK or model imports."""
import json
import re
from hashlib import sha256


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def parse(suite, text, *, analyst=False, n_pages=0):
    """Extract only a complete short answer. Never mine numbers out of an explanation."""
    value = text.strip().lower().rstrip(".").strip()
    if suite == "pr":
        if value.startswith("[") and value.endswith("]"):
            value = value[1:-1].strip()
        match = re.fullmatch(r"([0-9]{1,5})\s*,\s*([0-9]{1,5})\s*,\s*([0-9]{1,5})", value)
        return (",".join(str(int(x)) for x in match.groups()) if match else None), []
    if suite != "qa":
        raise ValueError("Unknown task")
    if not analyst:
        return (value if value in ("yes", "no") else None), []
    match = re.fullmatch(r"(yes|no)[,\s]+([0-9]{1,2})[,\s]+([0-9]{1,2})", value)
    if not match:
        return None, []
    a, b = sorted(map(int, match.groups()[1:]))
    return match[1], [a, b] if 1 <= a < b <= n_pages else []


def tool(name, arguments, result):
    """Keep a comparable receipt without republishing patches, test text or passages."""
    return {"name": name, "arguments": arguments, "result_sha256": digest(result)}


def read_pages(task, pages):
    source = task["source"]
    selected = [{"page": i, "title": source["titles"][i-1], "text": source["paragraphs"][i-1]}
                for i in pages]
    return selected, tool("read_pages", {"id": task["id"], "pages": pages}, selected)


def prompts(task):
    source = task["source"]
    if task["suite"] == "pr":
        counts = ("Count distinct entries in each of the three arrays in this order: "
                  "patch, test_patch, FAIL_TO_PASS. Each string counts as one item, regardless "
                  "of directories or punctuation. Return only three integers separated by commas.")
        record = "Change " + task["id"] + "\n" + encode(source)
        return (record + "\n" + counts,
                record + "\nCheck the draft against the original lists. Correct any mistakes. " + counts)
    documents = "\n".join(f"[{i}] {title}\n{paragraph}"
                          for i, (title, paragraph) in enumerate(
                              zip(source["titles"], source["paragraphs"], strict=True), 1))
    question = task["question"]
    return ((f"{documents}\nQuestion: {question}\n"
            "Give your yes/no decision followed by the two different page numbers that support it. "
            "Use the bracketed page numbers above. Return exactly: yes or no, then a space, "
            "then the two page numbers separated by a space. No explanation."),
            (f"Question: {question}\nThe analyst selected these pages:\n<<PAGES>>\n"
            "Check the draft against those pages and correct it if needed. "
            "Answer the question with only yes or no. Do not include page numbers."))
