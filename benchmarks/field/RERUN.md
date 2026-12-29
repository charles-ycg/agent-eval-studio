# Run the two-agent experiment on Apple silicon

For fresh model replies, open two terminals at the repository root. Use zsh or Bash and a clean checkout without credentials. Setup needs internet access and about 2.6 GB for both models, plus the Python environments. Inference uses localhost. To score the saved replies instead, see [offline replay](README.md#try-it-offline).

## 1. Prepare the data and environments in terminal A

Run [the data preparation commands](SOURCES.md#prepare-the-files) first. Keep the same shell and its `work` variable. The recorded runs used macOS arm64, CPython 3.12.7 for the two SDKs and 3.13.1 for MLX LM and scoring.

```sh
work=$(cd "${work:?Run SOURCES.md first}" && pwd) && (
  set -eu
  test -s "$work/prepared/inputs.json"
  for sdk in langgraph crewai
  do
    python3.12 -m venv "$work/$sdk"
    "$work/$sdk/bin/python" -m pip install --only-binary=:all: -r "benchmarks/field/requirements-$sdk.txt"
    "$work/$sdk/bin/python" -m pip check
  done
  python3.13 -m venv "$work/mlx"
  "$work/mlx/bin/python" -m pip install --only-binary=:all: mlx-lm==0.32.2 mlx==0.33.0 transformers==5.27.1
  python3.13 -m venv "$work/score"
  "$work/score/bin/python" -m pip install --only-binary=:all: --require-hashes \
    -r benchmarks/tool_handoff/requirements-macos-arm64-py313.txt
  "$work/score/bin/python" -m pip check
)
```

## 2. Download, verify and serve one model in terminal A

Start with `qwen06` (Qwen3-0.6B-4bit). The [nine checksums](../../integrations/swarm/models.sha256) pin the files fetched from ModelScope’s moving `master` branch. For `qwen4` (Qwen3-4B-Instruct-2507-4bit), the [13 checksums](models4.sha256) include the upstream Qwen license. Stop if any check fails.

```sh
model=qwen06
(
  set -eu
  test -x "$work/mlx/bin/python"
  case "$model" in
    qwen06)
      base=https://modelscope.cn/models/mlx-community/Qwen3-0.6B-4bit/resolve/master
      sed -n 's|  weights/Qwen3-0\.6B-4bit/|  |p' integrations/swarm/models.sha256 > "$work/$model.sha256" ;;
    qwen4)
      base=https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/resolve/50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b
      cp benchmarks/field/models4.sha256 "$work/$model.sha256" ;;
    *) exit 1 ;;
  esac
  mkdir -p "$work/$model"
  license=https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/resolve/cdbee75f17c01a7cc42f958dc650907174af0554
  while read -r digest file
  do
    [ -f "$work/$model/$file" ] && continue
    url=$base
    if [ "$file" = LICENSE ]; then url=$license; fi
    curl -q -fsSL --proto '=https' --retry 2 --remove-on-error "$url/$file" -o "$work/$model/$file"
  done < "$work/$model.sha256"
  cd "$work/$model"
  shasum -a 256 -c "$work/$model.sha256"
  scratch=$(mktemp -d "$work/server.XXXXXX")
  printf 'work=%q model=%s\n' "$work" "$model"
  env -i PATH=/usr/bin:/bin LANG=en_US.UTF-8 HOME="$scratch" TMPDIR="$scratch" \
    HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false \
    "$work/mlx/bin/python" -IB -m mlx_lm server --model "$PWD" \
    --host 127.0.0.1 --port 48137 --allowed-origins http://127.0.0.1:48137 \
    --temp 0 --chat-template-args '{"enable_thinking":false}'
)
```

## 3. Capture and score in terminal B

Wait for `Starting httpd at 127.0.0.1 on port 48137`. Paste the `work=… model=…` line printed by terminal A into B. The client uses the server's default model, so the label must match. Each SDK makes 240 local calls, two per task, with a 128-token limit per reply. Only scoring uses the answer key.

```sh
(
  set -eu
  out=$(mktemp -d "$work/$model-run.XXXXXX")
  echo "Results in $out"
  for sdk in langgraph crewai
  do
    tmp=$(mktemp -d "$out/home.XXXXXX")
    env -i PATH=/usr/bin:/bin LANG=en_US.UTF-8 HOME="$tmp" TMPDIR="$tmp" XDG_DATA_HOME="$tmp" \
      PYTHON_DOTENV_DISABLED=1 OTEL_SDK_DISABLED=true \
      "$work/$sdk/bin/python" -B -E -s -m benchmarks.field.capture "$sdk" \
      "$work/prepared/inputs.json" "$out/$model-$sdk.jsonl" --port 48137
  done
  python3.13 -B -E -s -m benchmarks.field.replay --model "$model" --folder "$out" \
    --prepared "$work/prepared" --pairs "$out/pairs.json"
  "$work/score/bin/python" -IB benchmarks/field/compare.py "$out/pairs.json" > "$out/$model-external.json"
  python3.13 -B -E -s -m benchmarks.field.replay --model "$model" --folder "$out" \
    --prepared "$work/prepared" --studio "$out/studio.json" --details "$out/checks.jsonl"
)
```

Expect four rows of 60 cases and 240 verdicts in `checks.jsonl`. Stop the server with Ctrl+C in A. Repeat steps 2–3 with `model=qwen4`. Keep partial runs and label retries as described in the [protocol](PROTOCOL.md). Hardware and package differences can change replies even at temperature zero.

**中文**　在项目根目录打开两个终端。A 先按[数据说明](SOURCES.md)生成题目和答案，再安装依赖、校验权重并启动模型。把 A 打印的 `work=… model=…` 复制到 B，等服务就绪再采集和评分。每个模型应有 240 条判定。先在 A 按 Ctrl+C 停服，再改用 `model=qwen4` 重做第 2、3 步。两轮分别保存，分数可能有差异。
