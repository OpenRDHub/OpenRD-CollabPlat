**简体中文** · [English](README.en.md)

# 审查流程

欢迎任何人参与审查和贡献，中文或英文都可以。PR 描述用什么语言，审查意见就用什么语言。

## 规则在哪里

- **审查规则**：[checklist.md](checklist.md)（中文）和 [checklist.en.md](checklist.en.md)（英文）。两版内容和规则编号一一对应，人工审查、Copilot、Codex 和 AI 自审都用这两份。
- **Copilot 自动审查**：读取 `.github/copilot-instructions.md`（由中文版生成），以及 `.github/instructions/` 下按目录区分的规则。
- **Codex**：读取仓库根目录 `AGENTS.md` 中的"Review guidelines"一节（由英文版生成）。
- **Claude Code**：读取根目录的 `CLAUDE.md`，它通过 `@AGENTS.md` 引入同一份说明和审查规则。
- 修改规则时，**中英文两个 checklist 要一起改**，然后运行 `python3 scripts/sync_review_guidelines.py`。CI 会检查两版的规则编号是否一致。

## 用 AI 自审

提交 PR 之前，可以把下面这段交给你常用的 AI 工具，把 `<改动>` 换成你的 diff 或分支：

```text
你是 OpenRD 协作平台的代码审查者。请按照 docs/review/checklist.md 中的规则审查 <改动>。
每条意见写明：严重程度（P0/P1/P2）、规则编号（如 [PRIV-1]）、文件和行号、问题、在什么情况下会出错、建议怎么改。
只报告读过代码后能确认的问题，不确定的标"待确认"。不报告纯格式问题。
```

AI 的审查结果只是参考。合并仍然需要代码负责人批准。

## 时限

| 情况 | 要求 |
|---|---|
| 新 PR 或 issue | 7 天内要有人回复，哪怕只是"收到了，某某会看" |
| PR 开了 14 天 | 决定合并还是关闭；不能一直挂着 |
| 按审查意见改完 | 在 PR 页面点 **Re-request review**，不要关掉重开 |

## PR 规模和依赖

- 一个 PR 只做一件事。改动超过约 600 行（不算锁文件和自动生成的文件）时，要在 PR 里说明为什么不能拆分。
- 多个 PR 改了同样的文件时，在描述里写清依赖关系和建议的合并顺序。

## CI 没通过怎么办

分支保护只要求一个检查 `ci-ok` 通过，它汇总了下面这些任务。在 PR 页面点开失败的任务，就能看到具体原因。CI 的提示信息都是中英双语的。

| 任务 / 步骤 | 检查什么 | 怎么修 |
|---|---|---|
| 安全护栏 · 禁止提交的文件 | 压缩包、`.env`、依赖目录、构建缓存、密钥文件、医学影像、超过 5MB 的文件 | 从提交里删掉，并加进 `.gitignore` |
| 安全护栏 · 脱敏检查 | 本次**新增的行**里的手机号、身份证号、微信号、邮箱、病历号，以及名字像病历或证件的图片和文档 | 真实信息：删除，原件只放飞书。虚构数据：手机号用中间四位是 0000 的号码，或在同一行加 `pii:allow` |
| 安全护栏 · gitleaks | 本次提交里的密钥和密码 | 删除，并**立即更换**这个密钥（见下一节） |
| 安全护栏 · 审查规则同步 | 中英文规则编号是否一致；`AGENTS.md`、`copilot-instructions.md` 是否和 checklist 同步；Copilot 文件是否超过 4,000 字符 | 两个 checklist 一起改，然后运行 `python3 scripts/sync_review_guidelines.py` |
| 格式和 oxlint | **本次改动的文件**是否已格式化，以及 oxlint | 后端 `uv run ruff format <文件>`；前端 `npx prettier --write <文件>` |
| 前端 · ESLint | 包括无障碍规则。已有问题记录在 `frontend/eslint-suppressions.json` 里，只拦新问题 | 按提示修改。修好了旧问题，就运行 `npx eslint . --prune-suppressions` 并提交更新后的文件 |
| 前端 · 预构建 | 类型检查、生产构建、构建产物检查 | 按报错修改。构建产物大小记录在任务摘要里 |
| 后端 | ruff 检查、在全新数据库上跑迁移、测试 | 按报错修改 |
| 依赖审查 | 新引入的依赖有没有高危漏洞 | 换版本或换依赖 |

## 敏感信息误提交了怎么办

1. **立即更换**泄露的密码和密钥。只删除文件不够，别人可能已经下载了。
2. 删除文件，并把它加进 `.gitignore`。
3. 联系 GitHub Support，清除缓存和 PR 引用。
4. 在 PR 里写上处置结论，例如"已轮换、已联系 GitHub Support"。**不要写任何具体的值**。
