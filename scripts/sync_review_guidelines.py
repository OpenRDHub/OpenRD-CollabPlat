#!/usr/bin/env python3
"""同步审查规则 / Sync the review rules.

- docs/review/checklist.md（中文）    -> .github/copilot-instructions.md
- docs/review/checklist.en.md（英文） -> AGENTS.md

另外检查 / Also checks:
- 中英文两版的规则编号一致 / the Chinese and English rule IDs match
- Copilot 说明文件不超过 4,000 字符 / the Copilot instructions file stays under 4,000 characters

用法 / Usage:
    python3 scripts/sync_review_guidelines.py          # 同步 / sync
    python3 scripts/sync_review_guidelines.py --check  # 只检查（CI 使用）/ check only (used by CI)
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ZH = ROOT / "docs/review/checklist.md"
EN = ROOT / "docs/review/checklist.en.md"
TARGETS = {
    ZH: [ROOT / ".github/copilot-instructions.md"],  # Copilot code review
    EN: [ROOT / "AGENTS.md"],  # Codex、Claude Code（通过 CLAUDE.md 引入）
}
COPILOT_FILE = ROOT / ".github/copilot-instructions.md"
COPILOT_LIMIT = 4000
START = "<!-- review-rules:start -->"
END = "<!-- review-rules:end -->"
RULE_ID = re.compile(r"\*\*\[([A-Z0-9]+-\d+)\]\*\*")


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


def block_span(text: str, path: Path) -> tuple[int, int]:
    start, end = text.find(START), text.find(END)
    if start == -1 or end == -1 or end < start:
        raise SystemExit(f"{rel(path)}: 找不到 / missing {START} {END}")
    return start + len(START), end


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--check", action="store_true", help="只检查，不写文件 / check only"
    )
    args = parser.parse_args()
    errors: list[str] = []

    rules: dict[Path, str] = {}
    for source in (ZH, EN):
        text = source.read_text(encoding="utf-8")
        s, e = block_span(text, source)
        rules[source] = text[s:e]

    zh_ids = RULE_ID.findall(rules[ZH])
    en_ids = RULE_ID.findall(rules[EN])
    if zh_ids != en_ids:
        only_zh = sorted(set(zh_ids) - set(en_ids))
        only_en = sorted(set(en_ids) - set(zh_ids))
        errors.append(
            "中英文规则编号不一致 / Rule IDs differ between Chinese and English"
            + (
                f"；只在中文版 / only in Chinese: {', '.join(only_zh)}"
                if only_zh
                else ""
            )
            + (
                f"；只在英文版 / only in English: {', '.join(only_en)}"
                if only_en
                else ""
            )
            + ("；顺序不同 / order differs" if not only_zh and not only_en else "")
        )

    changed: list[str] = []
    for source, targets in TARGETS.items():
        for target in targets:
            text = target.read_text(encoding="utf-8")
            s, e = block_span(text, target)
            if text[s:e] == rules[source]:
                continue
            if args.check:
                errors.append(
                    f"{rel(target)} 与 {rel(source)} 不一致 / is out of sync with {rel(source)}"
                )
            else:
                target.write_text(text[:s] + rules[source] + text[e:], encoding="utf-8")
                changed.append(rel(target))

    size = len(COPILOT_FILE.read_text(encoding="utf-8"))
    if size > COPILOT_LIMIT:
        errors.append(
            f"{rel(COPILOT_FILE)} 有 {size} 个字符，超过 {COPILOT_LIMIT}，Copilot 可能读不到后面的规则 / "
            f"has {size} characters (> {COPILOT_LIMIT}); Copilot may ignore the rest"
        )

    if not args.check:
        print(
            "已同步 / Synced: "
            + (", ".join(changed) if changed else "无需更新 / up to date")
        )
    if errors:
        for err in errors:
            print("✗ " + err)
        print(
            "请修改 docs/review/checklist.md 和 checklist.en.md，然后运行 / "
            "Edit both checklists, then run: python3 scripts/sync_review_guidelines.py"
        )
        return 1
    if args.check:
        print(
            f"审查规则一致 / Review rules in sync（{len(zh_ids)} 条规则 / rules, Copilot {size} 字符 / chars）"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
