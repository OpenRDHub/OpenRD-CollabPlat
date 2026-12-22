[简体中文](README.md) · **English**

# Review process

Everyone is welcome to review and contribute, in Chinese or English. Reviews are written in the language of the PR description.

The product itself (the UI, the PRD, and most docs) is in Chinese, because the patients and families who use it are in China. Code, commit messages, and the review rules are available in English.

## Where the rules live

- **Review rules**: [checklist.en.md](checklist.en.md) (English) and [checklist.md](checklist.md) (Chinese). Both versions have the same content and the same rule IDs. Human reviewers, Copilot, Codex, and AI self-reviews all use them.
- **Copilot code review** reads `.github/copilot-instructions.md` (generated from the Chinese version) and the path-specific rules in `.github/instructions/`.
- **Codex** reads the "Review guidelines" section of `AGENTS.md` at the repository root (generated from the English version).
- **Claude Code** reads `CLAUDE.md` at the root, which pulls in the same instructions and rules through `@AGENTS.md`.
- When changing a rule, **edit both checklists**, then run `python3 scripts/sync_review_guidelines.py`. CI checks that both versions have the same rule IDs.

## Self-review with an AI tool

Before opening a PR, you can give this prompt to your AI tool, replacing `<change>` with your diff or branch:

```text
You are a code reviewer for the OpenRD collaboration platform. Review <change> against the rules in docs/review/checklist.en.md.
For each finding, give: severity (P0/P1/P2), rule ID (e.g. [PRIV-1]), file and line, the problem, when it breaks, and a suggested fix.
Only report problems you can confirm from the code; mark anything uncertain as "needs confirmation". Don't report pure formatting issues.
```

AI review results are advisory. Merging still requires approval from a code owner.

## Response times

| Situation | Expectation |
|---|---|
| New PR or issue | Someone replies within 7 days, even if only "got it, X will take a look" |
| PR open for 14 days | Decide whether to merge or close it; don't leave it hanging |
| Review feedback addressed | Click **Re-request review** on the PR; don't close it and open a new one |

## PR size and dependencies

- One PR does one thing. If a PR changes more than about 600 lines (excluding lockfiles and generated files), explain in the PR why it can't be split.
- When several PRs touch the same files, describe the dependencies and the suggested merge order.

## Language for titles, descriptions, and commits

Chinese or English are both fine; you don't need to write both. We suggest:

| Item | How | Example |
|---|---|---|
| PR title | An English type prefix (`feat`, `fix`, `docs`, `ci`, `chore`, `refactor`, `test`) followed by a description in Chinese or English. Don't write titles in both languages: they get too long and are cut off in lists | `fix(tasks): keep recruitment open after approval` |
| PR description | Follow the PR template, in whichever language you're most comfortable with | — |
| English summary | If the change affects outside contributors (CI, review rules, docs, accessibility, newcomer tasks), add a 1–3 line English summary at the top of a Chinese description | `> **English summary**: ...` |
| Commit messages | Same format as PR titles | `fix(mocks): keep recruitment open after approvals` |
| Review comments | In the language of the PR description, citing rule IDs | `[PRIV-5] This endpoint is reachable without signing in...` |

If you write in English, you don't need to add Chinese; reviewers will reply in English.

## When CI fails

Branch protection only requires one check, `ci-ok`, which aggregates the jobs below. Open the failed job on the PR page to see the reason. CI messages are bilingual (Chinese and English).

| Job / step | What it checks | How to fix |
|---|---|---|
| Guards · forbidden files | Archives, `.env`, dependency folders, build caches, key files, medical images, files over 5 MB | Remove them from the commit and add them to `.gitignore` |
| Guards · personal data check | Phone numbers, ID numbers, WeChat IDs, emails, and medical record numbers in **lines added** by the PR, plus images and documents whose names suggest medical records or ID cards | Real data: remove it and keep the original only in Feishu. Fictional data: use a phone number whose middle four digits are `0000`, or add `pii:allow` on the same line |
| Guards · gitleaks | Secrets and passwords in the PR's commits | Remove them and **rotate the secret immediately** (see the next section) |
| Guards · review rules in sync | Chinese and English rule IDs match; `AGENTS.md` and `copilot-instructions.md` match the checklists; the Copilot file stays under 4,000 characters | Edit both checklists, then run `python3 scripts/sync_review_guidelines.py` |
| Format & oxlint | Whether **the files changed in the PR** are formatted and pass oxlint | Backend: `uv run ruff format <files>`; frontend: `npx prettier --write <files>` |
| Frontend · ESLint | Includes accessibility rules. Existing problems are listed in `frontend/eslint-suppressions.json`; only new problems fail | Fix what it reports. If you fixed an existing problem, run `npx eslint . --prune-suppressions` and commit the updated file |
| Frontend · pre-build | Type check, production build, and bundle checks | Fix the reported errors. Bundle sizes are shown in the job summary |
| Backend | ruff, migrations on a fresh database, tests | Fix the reported errors |
| Dependency review | Whether a newly added dependency has a high-severity vulnerability | Pick another version or another dependency |

## If you committed sensitive data by mistake

1. **Rotate** the leaked password or key immediately. Deleting the file isn't enough; someone may already have downloaded it.
2. Delete the file and add it to `.gitignore`.
3. Contact GitHub Support to purge cached views and pull-request references.
4. Record what you did in the PR, e.g. "rotated, GitHub Support contacted". **Never include the actual values.**
