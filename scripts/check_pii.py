#!/usr/bin/env python3
"""脱敏检查：找出提交中可能出现的患者或个人信息。

检查内容：手机号、身份证号（校验日期和校验位）、微信号、邮箱、病历号/住院号，
以及文件名像病历、化验单、证件照的图片和文档、医学影像原始文件。

用法：
    python3 scripts/check_pii.py --base <sha>   # 只检查相对 <sha> 新增的行和新增的文件（PR 使用）
    python3 scripts/check_pii.py --all          # 检查仓库里所有已跟踪的文件（排查存量用）

输出只显示打码后的值，避免把个人信息写进公开的 CI 日志。
确实是虚构的测试数据时，在同一行加上 `pii:allow`，或者把值加进 scripts/pii_allowlist.txt。
"""

from __future__ import annotations

import argparse
import io
import re
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST_FILE = ROOT / "scripts/pii_allowlist.txt"

SKIP_FILES = {
    "package-lock.json",
    "uv.lock",
    "pnpm-lock.yaml",
    "yarn.lock",
    "eslint-suppressions.json",
}
SKIP_DIRS = {"node_modules", ".venv", "dist", ".git"}
BINARY_EXT = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".zip",
    ".7z",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".mp4",
    ".mp3",
    ".mov",
    ".svgz",
}
OFFICE_EXT = {".docx", ".xlsx", ".pptx"}
MEDICAL_IMAGE_EXT = (".dcm", ".dicom", ".nii", ".nii.gz", ".nrrd", ".mha", ".mhd")
SENSITIVE_NAME = re.compile(
    r"病历|化验|检验|检查报告|检测报告|诊断|处方|出院|身份证|医保卡|就诊卡"
)
SENSITIVE_NAME_EXT = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".pdf",
    ".docx",
    ".doc",
    ".heic",
}

PHONE = re.compile(r"(?<![0-9A-Za-z])1[3-9]\d{9}(?![0-9A-Za-z])")
ID_CARD = re.compile(r"(?<![0-9A-Za-z])\d{17}[\dXx](?![0-9A-Za-z])")
WECHAT = re.compile(
    r"(?:微信号?|wechat|wx)\s*[:：]\s*([A-Za-z][-_A-Za-z0-9]{5,19})", re.IGNORECASE
)
# 顶级域名必须是字母，这样 ruff@0.15.18 这类版本号、user@127.0.0.1 这类地址不会被当成邮箱
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})")
RECORD_NO = re.compile(
    r"(病历号|住院号|门诊号|就诊卡号|医保卡号|病案号)\s*[:：]?\s*([A-Za-z0-9-]{5,})"
)
IPV4 = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")
SAFE_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "test.com",
    "localhost",
    "noreply.github.com",
    "users.noreply.github.com",
    "github.com",
}
ID_WEIGHTS = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
ID_CHECK = "10X98765432"


@dataclass
class Finding:
    path: str
    line: int | None
    kind: str
    masked: str
    raw: str = (
        ""  # 原始值，只用于比较，不会输出 / used for comparison only, never printed
    )


def load_allowlist() -> set[str]:
    if not ALLOWLIST_FILE.exists():
        return set()
    lines = ALLOWLIST_FILE.read_text(encoding="utf-8").splitlines()
    return {s.strip() for s in lines if s.strip() and not s.startswith("#")}


def valid_id_card(s: str) -> bool:
    try:
        date(int(s[6:10]), int(s[10:12]), int(s[12:14]))
    except ValueError:
        return False
    if not 1900 <= int(s[6:10]) <= 2100:
        return False
    total = sum(int(c) * w for c, w in zip(s[:17], ID_WEIGHTS))
    return ID_CHECK[total % 11] == s[17].upper()


def obviously_fake_phone(s: str) -> bool:
    # 视为测试号码：13800138000；后 7 位全相同（13888888888）；中间四位是 0000（13800000001）
    return (
        s in {"13800138000", "13900139000"} or len(set(s[4:])) == 1 or s[3:7] == "0000"
    )


def scan_text(
    path: str, lines: list[tuple[int | None, str]], allow: set[str]
) -> list[Finding]:
    found: list[Finding] = []
    for lineno, text in lines:
        if "pii:allow" in text:
            continue
        for m in PHONE.finditer(text):
            v = m.group(0)
            if v not in allow and not obviously_fake_phone(v):
                found.append(
                    Finding(path, lineno, "手机号 / phone", f"{v[:3]}****{v[-4:]}", v)
                )
        for m in ID_CARD.finditer(text):
            v = m.group(0)
            if v not in allow and valid_id_card(v):
                found.append(
                    Finding(
                        path,
                        lineno,
                        "身份证号 / ID number",
                        f"{v[:6]}********{v[-4:]}",
                        v,
                    )
                )
        for m in WECHAT.finditer(text):
            v = m.group(1)
            if v not in allow:
                found.append(
                    Finding(path, lineno, "微信号 / WeChat ID", f"{v[:2]}***", v)
                )
        for m in EMAIL.finditer(text):
            v, domain = m.group(0), m.group(1).lower()
            if (
                v not in allow
                and domain not in SAFE_EMAIL_DOMAINS
                and not domain.endswith(".local")
                and not IPV4.fullmatch(
                    domain
                )  # 数据库连接串里的 user:password@127.0.0.1
            ):
                found.append(
                    Finding(path, lineno, "邮箱 / email", f"{v[0]}***@{domain}", v)
                )
        for m in RECORD_NO.finditer(text):
            if m.group(2) not in allow:
                found.append(Finding(path, lineno, m.group(1), "***", m.group(2)))
    return found


def check_file_name(path: str) -> Finding | None:
    lower = path.lower()
    if lower.endswith(MEDICAL_IMAGE_EXT):
        return Finding(
            path,
            None,
            "医学影像原始文件 / raw medical image",
            "不要提交原始影像 / don't commit raw images",
        )
    suffix = Path(lower).suffix
    if suffix in SENSITIVE_NAME_EXT and SENSITIVE_NAME.search(Path(path).name):
        return Finding(
            path,
            None,
            "疑似病历、化验单或证件 / looks like a medical record or ID",
            "请确认已脱敏 / confirm it is de-identified",
        )
    return None


def office_lines(data: bytes) -> list[tuple[int | None, str]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = " ".join(
                z.read(n).decode("utf-8", "ignore")
                for n in z.namelist()
                if n.endswith(".xml")
                and ("word/" in n or "sheet" in n or "slides/" in n)
            )
    except zipfile.BadZipFile:
        return []
    return [(None, re.sub(r"<[^>]+>", " ", xml))]


def skip(path: str) -> bool:
    p = Path(path)
    return (
        p.name in SKIP_FILES
        or any(part in SKIP_DIRS for part in p.parts)
        or p.suffix.lower() in BINARY_EXT
    )


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True
    ).stdout


def base_text(base: str, path: str) -> str:
    try:
        return git("show", f"{base}:{path}").decode("utf-8", "replace")
    except subprocess.CalledProcessError:
        return ""  # 新文件 / new file


def added_lines(base: str) -> dict[str, list[tuple[int | None, str]]]:
    """解析 git diff，只取新增的行。"""
    out = git(
        "diff", "-U0", "--no-color", "--no-ext-diff", "--diff-filter=ACMR", base, "HEAD"
    )
    files: dict[str, list[tuple[int | None, str]]] = {}
    current: str | None = None
    lineno = 0
    for raw in out.decode("utf-8", "replace").splitlines():
        if raw.startswith("+++ "):
            current = raw[6:] if raw.startswith("+++ b/") else None
            if current is not None:
                files.setdefault(current, [])
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            lineno = int(m.group(1)) if m else 0
        elif raw.startswith("+") and current is not None:
            files[current].append((lineno, raw[1:]))
            lineno += 1
    return files


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--base", help="只检查相对这个提交新增的行和文件")
    group.add_argument("--all", action="store_true", help="检查所有已跟踪的文件")
    args = parser.parse_args()
    allow = load_allowlist()
    findings: list[Finding] = []

    if args.base:
        new_files = (
            git("diff", "--name-only", "-z", "--diff-filter=AR", args.base, "HEAD")
            .decode()
            .split("\0")
        )
        for path in filter(None, new_files):
            if (f := check_file_name(path)) is not None:
                findings.append(f)
            if Path(path).suffix.lower() in OFFICE_EXT:
                findings += scan_text(
                    path, office_lines(git("show", f"HEAD:{path}")), allow
                )
        for path, lines in added_lines(args.base).items():
            if skip(path):
                continue
            new = scan_text(path, lines, allow)
            if new:
                # 基础分支上这个文件里已经有的值不算新增（例如只是重新格式化或移动了这一行）
                # Values already in this file on the base branch are not new (reformatted or moved lines)
                old = base_text(args.base, path)
                new = [f for f in new if not f.raw or f.raw not in old]
            findings += new
    else:
        for path in filter(None, git("ls-files", "-z").decode().split("\0")):
            if (f := check_file_name(path)) is not None:
                findings.append(f)
            full = ROOT / path
            if not full.is_file():
                continue
            if Path(path).suffix.lower() in OFFICE_EXT:
                findings += scan_text(path, office_lines(full.read_bytes()), allow)
            elif not skip(path):
                text = full.read_text(encoding="utf-8", errors="ignore")
                findings += scan_text(
                    path, list(enumerate(text.splitlines(), 1)), allow
                )

    if not findings:
        print("没有发现疑似个人信息。/ No personal data found.")
        return 0
    print(
        f"发现 {len(findings)} 处疑似个人信息（已打码）/ {len(findings)} possible findings (masked):"
    )
    for f in findings:
        where = f"{f.path}:{f.line}" if f.line else f.path
        print(f"  - {where}  {f.kind}  {f.masked}")
    for line in (
        "",
        "真实信息：请删除，原件只放飞书。",
        "Real data: remove it and keep the original only in Feishu.",
        "虚构数据：在同一行加 `pii:allow`，或把值加进 scripts/pii_allowlist.txt。",
        "Fictional data: add `pii:allow` on the same line, or list it in scripts/pii_allowlist.txt.",
        "推送到 GitHub 后即使删除也可能已被下载，见 docs/review/README.md。",
        "Once pushed, data may already be downloaded; see docs/review/README.en.md.",
    ):
        print(line)
    return 1


if __name__ == "__main__":
    sys.exit(main())
