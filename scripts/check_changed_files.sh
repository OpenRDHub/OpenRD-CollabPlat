#!/usr/bin/env bash
# 只检查本次 PR 改动的文件：
#   - Python：ruff format
#   - 前端：Prettier 格式 + oxlint
# 旧文件被改动时，需要把整个文件格式化。建议把"纯格式化"单独放在一个提交里，方便审查。
#
# 用法：scripts/check_changed_files.sh <base-sha>
# 兼容 macOS 自带的 bash 3.2。
set -euo pipefail

base="${1:?用法：scripts/check_changed_files.sh <base-sha>}"
cd "$(dirname "$0")/.."
status=0

py=()
while IFS= read -r -d '' f; do
  py+=("$f")
done < <(git diff --name-only -z --diff-filter=ACMR "$base" HEAD -- '*.py')

web=()
while IFS= read -r -d '' f; do
  web+=("${f#frontend/}")
done < <(git diff --name-only -z --diff-filter=ACMR "$base" HEAD -- \
  'frontend/*.ts' 'frontend/*.vue' 'frontend/*.css' 'frontend/*.js' 'frontend/*.mjs')

if [ "${#py[@]}" -gt 0 ]; then
  echo "== ruff format：${#py[@]} 个 Python 文件 / Python files"
  uvx ruff@0.15.18 format --check "${py[@]}" || status=1
fi

if [ "${#web[@]}" -gt 0 ]; then
  echo "== Prettier：${#web[@]} 个前端文件 / frontend files"
  (cd frontend && npx --no-install prettier --check "${web[@]}") || status=1

  lint=()
  for f in "${web[@]}"; do
    case "$f" in
      *.css) ;;
      *) lint+=("$f") ;;
    esac
  done
  if [ "${#lint[@]}" -gt 0 ]; then
    echo "== oxlint：${#lint[@]} 个前端文件 / frontend files"
    (cd frontend && npx --no-install oxlint --deny-warnings "${lint[@]}") || status=1
  fi
fi

if [ "$status" -ne 0 ]; then
  echo
  echo "有文件没通过检查。修复方法 / Some files failed. To fix:"
  echo "  后端 / backend:  (cd backend && uv run ruff format <files>)"
  echo "  前端 / frontend: (cd frontend && npx prettier --write <files>), then fix what oxlint reports"
fi
exit "$status"
