# Local pre-push check · 本地推送前检查

Opt in per clone. Install Git, Python 3.10+ and Gitleaks 8.30.1 on `PATH`. Review `scripts/pre-push`, then run this in the target Git repository root using a POSIX shell. For a source ZIP, set `src` to the extracted script's absolute path.

按克隆仓库自愿启用，同一仓库的工作树共用钩子。请将 Git、Python 3.10+ 和 Gitleaks 8.30.1 加入 `PATH`。先检查脚本，再从目标 Git 仓库根目录执行。使用源码 ZIP 时，把 `src` 改为解压后脚本的绝对路径。

```sh
(
  set -euC
  src=scripts/pre-push
  test -r "$src"
  python3 --version
  gitleaks version
  if git config --get core.hooksPath >/dev/null; then
    echo "Custom hooks path. Keep your existing setup." >&2
    exit 1
  fi
  hook=$(git rev-parse --git-path hooks/pre-push)
  if test -e "$hook" || test -L "$hook"; then
    echo "Existing hook. No changes made." >&2
    exit 1
  fi
  mkdir -p "$(dirname "$hook")"
  cat "$src" > "$hook"
  chmod +x "$hook"
)
```

This copies the hook once and leaves Git settings unchanged. If you already manage hooks, keep that setup. To chain checks, pass the **same complete stdin** to each and stop on any failure. To disable this copy, verify `git rev-parse --git-path hooks/pre-push` still points to the file you installed and run `chmod -x` on that file.

安装只复制一次，不改 Git 配置。已有钩子或自定义路径时保留原配置。手工串联检查时，每个钩子都要收到**完整的同一份标准输入**，任一失败都应中止推送。撤回时先用 `git rev-parse --git-path hooks/pre-push` 核对路径，确认是自己安装的副本后，对该文件执行 `chmod -x`。

## Scope · 范围

Each distinct outgoing commit gets a full snapshot scan and a scan of all reachable file history, including merges. This covers new branches, force pushes and tags pointing to commits. Deletions pass. For a direct blob or tree, publish a commit containing the files instead. Missing tools, shallow history, scan errors and findings block the push. Check locally with `gitleaks git --redact=100 --log-opts="--root -m HEAD"` using the intended ref in place of `HEAD`. Remove sensitive data from all affected commits and rotate exposed credentials.

每个待推送的提交端点都会检查完整快照和全部可达文件历史，包含合并、新建分支、强推及指向提交的标签。纯删除放行。直接指向 blob 或 tree 的引用请改为推送包含这些文件的提交。缺少工具、浅克隆、检查异常或命中均会阻止推送。可用上面的命令在本机排查，将 `HEAD` 换成实际引用。清理所有相关提交并轮换已暴露的凭证。

The hook uses Gitleaks defaults unless overridden by its configuration environment variables. It omits commit messages and tag annotations. Local hooks can be bypassed and provide no server-side enforcement.

默认采用 Gitleaks 内置规则，配置环境变量可覆盖规则。检查不含提交说明和标签注释。本地钩子可被绕过，无法提供服务端强制保护。
