#!/usr/bin/env python3
"""拦截不应该提交到仓库的文件：压缩包、环境变量文件、依赖目录、构建缓存、密钥文件和大文件。

用法：
    python3 scripts/check_forbidden_files.py               # 检查仓库里所有已跟踪的文件
    python3 scripts/check_forbidden_files.py --base <sha>  # 只检查相对 <sha> 新增或修改的文件（PR 使用）
"""

from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 5 * 1024 * 1024  # 5 MB

# (匹配规则, 原因)。规则匹配文件名，或路径中的任意一级目录。
FORBIDDEN_NAMES = [
    ("*.zip", "压缩包 / archive"),
    ("*.7z", "压缩包 / archive"),
    ("*.rar", "压缩包 / archive"),
    ("*.tar", "压缩包 / archive"),
    ("*.tgz", "压缩包 / archive"),
    ("*.tar.gz", "压缩包 / archive"),
    ("*.tar.xz", "压缩包 / archive"),
    (".env", "环境变量文件 / env file (may contain secrets)"),
    (".env.*", "环境变量文件 / env file (may contain secrets)"),
    ("*.pem", "密钥或证书 / key or certificate"),
    ("*.key", "密钥 / private key"),
    ("id_rsa*", "SSH 密钥 / SSH key"),
    ("*.sqlite", "数据库文件 / database file"),
    ("*.sqlite3", "数据库文件 / database file"),
    ("*.db", "数据库文件 / database file"),
    ("*.dump", "数据库导出 / database dump"),
    (".DS_Store", "系统文件 / OS file"),
    ("*.dcm", "医学影像原始文件 / raw medical image"),
    ("*.dicom", "医学影像原始文件 / raw medical image"),
    ("*.nii", "医学影像原始文件 / raw medical image"),
    ("*.nii.gz", "医学影像原始文件 / raw medical image"),
    ("*.nrrd", "医学影像原始文件 / raw medical image"),
    ("*.mha", "医学影像原始文件 / raw medical image"),
    ("*.mhd", "医学影像原始文件 / raw medical image"),
]
ALLOWED_NAMES = {".env.example"}
FORBIDDEN_DIRS = {
    "node_modules": "依赖目录 / dependency folder",
    ".venv": "Python 虚拟环境 / Python virtualenv",
    "venv": "Python 虚拟环境 / Python virtualenv",
    "__pycache__": "Python 缓存 / Python cache",
    ".vite": "Vite 构建缓存 / Vite cache",
    "dist": "构建产物 / build output",
    "coverage": "测试覆盖率报告 / coverage report",
}


def git_lines(*args: str) -> list[str]:
    out = subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    )
    return [line for line in out.stdout.splitlines() if line]


def check(path: str) -> str | None:
    p = PurePosixPath(path)
    for part in p.parts[:-1]:
        if part in FORBIDDEN_DIRS:
            return FORBIDDEN_DIRS[part]
    if p.name not in ALLOWED_NAMES:
        for pattern, reason in FORBIDDEN_NAMES:
            if fnmatch.fnmatch(p.name, pattern):
                return reason
    full = ROOT / path
    if full.is_file() and full.stat().st_size > MAX_BYTES:
        return f"文件超过 / larger than {MAX_BYTES // 1024 // 1024} MB"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="只检查相对这个提交新增或修改的文件")
    args = parser.parse_args()

    if args.base:
        files = git_lines(
            "diff", "--name-only", "--diff-filter=ACMR", args.base, "HEAD"
        )
    else:
        files = git_lines("ls-files")

    problems = [(f, reason) for f in files if (reason := check(f))]
    if not problems:
        print(
            f"检查了 {len(files)} 个文件，没有发现不应提交的文件。/ Checked {len(files)} files: OK."
        )
        return 0

    print("发现不应提交的文件 / Files that must not be committed:")
    for f, reason in problems:
        print(f"  - {f}：{reason}")
    print("\n请从提交中删除这些文件，并把它们加进 .gitignore。")
    print("Remove them from the commit and add them to .gitignore.")
    print(
        "如果误提交了密码或密钥，删除文件之后还必须更换密码，见 docs/review/README.md。"
    )
    print(
        "If you committed a password or key, rotate it as well; see docs/review/README.en.md."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
