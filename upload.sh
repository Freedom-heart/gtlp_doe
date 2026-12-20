#!/usr/bin/env bash
# No password or key is bundled. Git uses the operator's normal SSH configuration.
set -euo pipefail
cd -- "$(dirname -- "$0")"
remote='ssh://git@gitea.ffolab.top:2223/DiffOptics/doe-gtlp.git'
branch=import/gtlp-1.0
folder=doe-gtlp-1.0
fail() { echo "停止上传：$*" >&2; exit 1; }

echo "目标：$remote"
echo "检查实验室内网和 SSH 仓库权限…"
refs=$(git ls-remote "$remote") || fail "请连接实验室内网，确认 SSH 密钥已获仓库授权。"
find_ref() { printf '%s\n' "$refs" | awk -v ref="$1" '$2==ref {print $1}'; }
echo "正在检查发布清单和文件完整性…"
sha256sum -c --quiet MANIFEST.sha256 || fail "文件缺失或变化，请在新目录解压完整 ZIP 后重试。"
work=$(mktemp -d "${TMPDIR:-/tmp}/gtlp-upload.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
git init -q --bare "$work"
repo() { git --git-dir="$work" "$@"; }
# Only stage the release files listed in the manifest, never personal outputs.
{ cut -c 67- MANIFEST.sha256; echo MANIFEST.sha256; } > "$work/files"
repo --work-tree="$PWD" -c core.autocrlf=false add -f --pathspec-from-file="$work/files"
source_tree=$(repo write-tree)
if [[ -z "$refs" ]]; then
  branch=main
  commit=$(repo -c user.name="GTLP Import" -c user.email=gtlp-import@localhost commit-tree "$source_tree" -m "Import GTLP v1.0.0 with measurements and examples")
  echo "空仓库，准备创建 main。"
else
  # Never update a pre-existing branch. Retain the original default tree.
  base_ref=HEAD
  if [[ -n "$(find_ref refs/heads/$branch)" ]]; then
    base_ref="refs/heads/$branch"
  fi
  [[ -n "$(find_ref "$base_ref")" ]] || fail "仓库已有内容但没有可用的默认分支，请先核对仓库。"
  repo fetch -q --no-tags --depth=1 "$remote" "$base_ref"
  base=$(repo rev-parse FETCH_HEAD)
  existing=$(repo rev-parse -q --verify "$base:$folder" || true)
  if [[ "$existing" == "$source_tree" || "$(repo rev-parse "$base^{tree}")" == "$source_tree" ]]; then
    echo "已核对：远端 $base_ref 已有完全相同的文件。"
    exit 0
  fi
  [[ "$base_ref" == HEAD && -z "$existing" ]] || fail "同名导入分支或目录已有不同内容，未覆盖。"
  tree=$( { repo ls-tree -z "$base" && printf '040000 tree %s\t%s\0' "$source_tree" "$folder"; } | repo mktree -z )
  commit=$(repo -c user.name="GTLP Import" -c user.email=gtlp-import@localhost commit-tree "$tree" -p "$base" -m "Import reviewed 0920 GT/LP code, raw measurements and results")
  echo "仓库非空，仅新建 $branch 分支，新增目录 $folder/。"
fi
echo "上传完整数据，可能需要几分钟，请勿关闭窗口。"
repo push --quiet "$remote" "$commit:refs/heads/$branch" || fail "Git 未确认推送成功，请检查写权限及服务端大文件限制。"
refs=$(git ls-remote "$remote" "refs/heads/$branch")
[[ "$(find_ref refs/heads/$branch)" == "$commit" ]] || fail "推送后远端提交校验失败。"
echo "上传成功，远端提交已核对。"
echo "分支 $branch"
echo "提交 $commit"
