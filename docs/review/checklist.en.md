[简体中文](checklist.md) · **English**

# Code review checklist

This file and its Chinese version [checklist.md](checklist.md) are the **single source** of review rules. Human reviewers, Copilot code review, Codex, and anyone self-reviewing with an AI tool all use these rules.

- Every rule has a fixed ID such as `[PRIV-1]`. **The Chinese and English versions must have exactly the same IDs.** When you change a rule, update both files.
- The rules in `AGENTS.md` (English) and `.github/copilot-instructions.md` (Chinese) are generated from these two files. Don't edit them directly. After editing, run:

  ```bash
  python3 scripts/sync_review_guidelines.py
  ```

- CI checks that the generated copies are in sync, that the Chinese and English IDs match, and that the Copilot instructions file stays under 4,000 characters.
- For the review process (response times, PR size, AI self-review), see [README.en.md](README.en.md).

<!-- review-rules:start -->
### Severity

- **P0**: Can cause a data leak, account takeover, production data corruption, or an outage. Must be fixed before merging.
- **P1**: Incorrect behavior; a permission or privacy hole; the UI reports success when nothing actually happened; frontend and backend disagree on a contract. Fix by default.
- **P2**: Maintainability, consistency, or accessibility improvements. Can be handled in a follow-up PR, but open an issue for it.

### How to write review comments

- For each comment, give: severity, rule ID (e.g. `[PRIV-1]`), file and line, what the problem is, when it breaks (or how to reproduce it), and a suggested fix.
- Write in the language of the PR description (Chinese or English).
- Only report problems you can confirm from the code. Mark anything uncertain as "needs confirmation" and say what information is missing.
- Don't report pure formatting or style issues; ruff, Prettier, oxlint, and ESLint handle those.

### 1. Security (P0 / P1)

- **[SEC-1]** Every new or changed backend endpoint must check permissions: `require_permissions`, `require_roles`, or a resource-level guard (such as `can_access_demand` or `is_task_member_or_leader`). A frontend route guard alone doesn't count.
- **[SEC-2]** Endpoints that read or write by resource ID must check the current user's relationship to that resource, so nobody can read or change someone else's demands, tasks, teams, messages, or attachments.
- **[SEC-3]** Verification-code, login, password-reset, and SMS endpoints must limit failed attempts and request rates. A verification code must be invalidated after it is checked and can't be reused.
- **[SEC-4]** After a password change, password reset, logout, or role change, existing login sessions must stop working.
- **[SEC-5]** No secrets, passwords, tokens, or database addresses in code, config, tests, docs, logs, or commits. Don't commit `.env`, archives, `node_modules`, `.venv`, or database dumps.
- **[SEC-6]** Don't add `v-html` or `innerHTML`. Links entered by users must have their scheme checked to block `javascript:` links.
- **[SEC-7]** Production configuration must not rely on unsafe defaults such as `JWT_SECRET_KEY=change-me` or `APP_ENV=development`.

### 2. Patient privacy (P0 / P1)

- **[PRIV-1]** A patient's original demand text, contact details, and attachments may only be seen by the submitter, the product manager handling it, and people with explicit permission. Everyone else sees only the de-identified public description.
- **[PRIV-2]** When adding a field that other users can see (nickname, description, attachment name, etc.), state whether it can contain personal information. Such fields should be optional and allow anonymity by default.
- **[PRIV-3]** Logs, error messages, and audit records must not contain full phone numbers, the original description of a condition, or test-report contents.
- **[PRIV-4]** Rare-disease patient groups are small, so a combination such as "disease + region + age" can identify a person. Consider combined information before showing anything publicly.
- **[PRIV-5]** **Pages visible without login** (project details, demand lists, etc.) can be seen by anyone and by search engines. They may only show the public introduction written by a product manager, never the patient's original text, contact details, or attachments.
- **[PRIV-6]** New features that involve health information must explain how users give informed consent, and whether they can delete or withdraw their data.

### 3. State and frontend–backend contracts (P1)

- **[CONS-1]** Task and demand status names and colors must come from the shared dictionary (`frontend/src/utils/dict.ts`). Don't write another mapping table inside a page. If a status is missing from the dictionary, add it there.
- **[CONS-2]** When adding or changing a status, update all of these together: the backend status-transition table, the frontend dictionary, the mocks (`frontend/src/mocks/`), and the tests.
- **[CONS-3]** When a backend endpoint's request or response fields change, update `frontend/src/api/`, the mocks, and the related tests in the same PR.
- **[CONS-4]** The frontend must not request a page size larger than the backend's `page_size` limit.
- **[CONS-5]** Anything the UI shows as "who did what, and when" must come from real records in the backend. Never fill it in with the current user's name or infer a record from the current status.
- **[CONS-6]** A statistic's name must match how it is calculated, and its definition must be stated: which time period, and which timestamp field (for example, is "conversion rate this month" based on creation time or conversion time?).

### 4. Product scope and user-facing wording (P2)

- **[SCOPE-1]** The platform only handles: receiving demands, showing projects, showing team and skill needs, onboarding developers, joining projects, and project details. Code collaboration belongs on GitHub; documents and task management belong in Feishu and WeChat. If a PR adds features of that kind to the platform (in-app chat, task assignment, approval flows, etc.), link the product decision behind it.
- **[SCOPE-2]** Text shown to users must use words they understand. Avoid internal terms such as "task hall", "demand hall", "work order", or "conversion". Each status has exactly one name across all pages.

### 5. Database migrations (P1)

- **[MIG-1]** Any change to `backend/app/models/` needs a matching Alembic migration. The migration must run on both a fresh database and one with existing data.
- **[MIG-2]** The PR description must state the release order (run the migration first or deploy the backend first) and how to roll back.
- **[MIG-3]** An operation that writes several tables (for example, converting a demand into a task) must run in a single transaction, with row locks (`with_for_update`) where concurrent requests are possible.

### 6. Tests (P1 / P2)

- **[TEST-1]** A bug fix must come with a test that reproduces the bug.
- **[TEST-2]** Assert the successful outcome, for example "returns 200 and the data was written". Asserting only "is not 400" isn't enough.
- **[TEST-3]** Permission-related changes must cover three cases: a user with permission, a user without permission, and a user unrelated to the resource.

### 7. Accessibility (P1 / P2)

- **[A11Y-1]** Clickable elements must be `<button>`, `<a>`, or `<router-link>`. Don't put `@click` on a `div`, `article`, or `section`.
- **[A11Y-2]** Every form control must be associated with a `<label for>` or have an `aria-label`.
- **[A11Y-3]** Show error messages next to the related control and connect them with `aria-describedby` and `aria-invalid`. A toast that disappears on its own isn't enough.
- **[A11Y-4]** Icon-only buttons must have a name that screen readers can announce.
- **[A11Y-5]** Text must have a contrast ratio of at least 4.5:1 against its background (3:1 for large text). Don't remove the focus outline (`outline: none`) unless an equally visible replacement is provided.
- **[A11Y-6]** Use rem for body font sizes; don't hard-code them in px.

### 8. PR scope (P2)

- **[PR-1]** One PR does one thing. If a PR changes more than about 600 lines (excluding lockfiles and generated files), explain why it can't be split.
- **[PR-2]** Don't commit AI working notes (`task_plan.md`, `findings.md`, `progress.md`, etc.) or build caches.
<!-- review-rules:end -->
