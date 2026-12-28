<!-- 中文或英文都可以，不要求中英对照。标题用英文类型前缀，例如 fix(tasks): ……；改动影响外部贡献者时，在开头加 1–3 行英文摘要。详见 docs/review/README.md
     Chinese or English are both fine; no need for both. Start the title with a type prefix, e.g. fix(tasks): ...; if the change affects outside contributors, add a 1–3 line English summary at the top. See docs/review/README.en.md -->

## 改了什么 / What changed

<!-- 这个 PR 做了什么、为什么做；关联的 issue 写在这里，例如 Closes #123
     What this PR does and why; link the issue here, e.g. Closes #123 -->

## 怎么测的 / How it was tested

<!-- 测试步骤和结果；改了界面请附截图或录屏
     Steps and results; add screenshots or a recording for UI changes -->

- [ ] 新增或修改了自动化测试（修 bug 时要有能复现它的测试） / Added or updated automated tests (bug fixes include a test that reproduces the bug)
- [ ] 本地跑过相关检查 / Ran the relevant checks locally (`uv run pytest`; `npm run type-check`, `npm run lint:check`)

## 影响范围 / Impact (check and explain what applies)

- [ ] **数据库迁移 / Database migration**：发布顺序 / release order: ；回滚方法 / rollback:
- [ ] **接口变动 / API change**：已同步修改 `frontend/src/api/`、Mock 和测试 / updated `frontend/src/api/`, mocks, and tests
- [ ] **权限或安全 / Permissions or security**：<!-- 谁能访问、怎么校验 / who can access it and how it is checked -->
- [ ] **患者数据或隐私 / Patient data or privacy**：<!-- 哪些信息展示给谁 / what is shown to whom -->
- [ ] **无障碍 / Accessibility**：已检查键盘操作、标签关联和对比度 / checked keyboard use, labels, and contrast

## 依赖的其他 PR / Related PRs

<!-- 依赖或改了同样文件的 PR，以及建议的合并顺序
     PRs this depends on or that touch the same files, and the suggested merge order -->

## 自查 / Self-check

- [ ] 按 `docs/review/checklist.md` 或 `checklist.en.md` 自审过 / Self-reviewed against `docs/review/checklist.en.md` (an AI tool is fine)
- [ ] 没有提交 `.env`、压缩包、`node_modules`、构建缓存或 AI 工作过程文件 / No `.env`, archives, `node_modules`, build caches, or AI working notes
- [ ] 改动不超过约 600 行，或已说明为什么不能拆分 / Under ~600 changed lines, or explained why it can't be split
