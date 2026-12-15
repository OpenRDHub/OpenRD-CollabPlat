[简体中文](README.md) · **English**

# OpenRD Collaboration Platform

The OpenRD Collaboration Platform ([openrd.info](https://openrd.info)) connects real needs from people living with rare diseases, and their families, with volunteers who can build solutions for them. It is maintained by [OpenRD](https://github.com/OpenRDHub), an open-source rare-disease community where patients, developers, researchers, designers, and clinicians work together.

> **Status:** live at [openrd.info](https://openrd.info) and under active development.
> The user interface and most product documents are in Chinese, because the patients and families who use the platform are in China. The code, the contribution guides, and the review rules are available in English, and **contributions in English or Chinese are equally welcome**.

## What the platform does

| The platform does | Handled elsewhere |
|---|---|
| Collects needs from patients and families | Code collaboration happens on **GitHub**, in each project's own repository |
| Shows the projects that grew out of those needs, with links to their GitHub repository and documents | Documents, meeting notes, and task management live in the community's **Feishu** and **WeChat** groups |
| Shows what each team is looking for: roles and skills | |
| Helps developers and other volunteers find a project and join it | |
| Lets patients and families follow a project's progress | |

## How it works

1. A patient or family member submits a need. (In the code, needs are called *demands*.)
2. A volunteer product manager talks with them, removes identifying details, and writes the need up.
3. Needs that the community decides to take on become projects. Each project page explains the goal and the team's needs, and links to the project's repository and documents.
4. Developers, designers, and other volunteers join the project. Development happens on GitHub.
5. The patient follows progress on the platform.

## Roles

| Role | Who | What they do on the platform |
|---|---|---|
| Requester | Patients and families | Submit needs and follow their progress |
| Builder | Volunteers: developers, designers, writers, and others | Browse projects and join a team |
| Product manager | Community volunteers who run projects | Review needs, talk with requesters, and set up projects |
| Super admin | Platform maintainers | Manage users, permissions, and system settings |

## Privacy comes first

The platform handles patients' health information. Rare-disease communities are small, so even a combination such as "disease + city + age" can identify a person.

- Original patient information is only visible to the people who need it. Anything public is de-identified first.
- Never put real patient data in code, tests, issues, or pull requests. CI scans every pull request for phone numbers, ID numbers, and similar data.
- The privacy rules (`[PRIV-1]` to `[PRIV-6]`) are part of the [review checklist](docs/review/checklist.en.md).

## Accessibility

Many of the people who use this platform are patients, older family members, or people with disabilities. Accessibility is a requirement, not an extra.

- CI lints the Vue code with accessibility rules. Existing problems are recorded in [`frontend/eslint-suppressions.json`](frontend/eslint-suppressions.json), and new code can't add more.
- Fixing one of those recorded problems is a good first contribution.
- The accessibility rules (`[A11Y-1]` to `[A11Y-6]`) are part of the [review checklist](docs/review/checklist.en.md).

## Tech stack

| Part | Stack |
|---|---|
| Backend | Python 3.12, FastAPI, async SQLAlchemy, PostgreSQL, Redis, Alembic, JWT; dependencies managed with [uv](https://docs.astral.sh/uv/) |
| Frontend | Vue 3, Vite, TypeScript, Pinia, Vue Router, [Reka UI](https://reka-ui.com/), Axios; MSW for an optional mock mode |

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | API server |
| `frontend/` | Web app |
| `docs/` | PRD and technical documents (Chinese); review rules in `docs/review/` (Chinese and English) |
| `demo/`, `showcase/` | Static prototypes and showcase pages, not production code |
| `scripts/` | CI checks you can also run locally |

## Getting started

You'll need Python 3.12 with uv, Node.js 20.19+ or 22.12+, PostgreSQL, and optionally Redis.

**Backend** (in `backend/`):

```bash
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- In `.env`, set `DATABASE_URL` to a PostgreSQL database you created.
- For local development, set `SMS_BACKEND=console`. Verification codes are then returned to the app and printed in the server log instead of being sent by SMS. This mode only works when `APP_ENV=development`.
- In development, if Redis isn't running, the backend falls back to an in-memory store.
- Tests need a separate database whose name ends with `_test`. See [backend/README.md](backend/README.md) for details (in Chinese).

**Frontend** (in `frontend/`):

```bash
npm ci
npm run dev
```

The app runs at `http://127.0.0.1:5173` and forwards `/api/v1` requests to the backend at `http://127.0.0.1:8000`. To try the UI without a backend, create `frontend/.env.local` with `VITE_ENABLE_MOCK=true`. See [DEVELOPMENT.md](DEVELOPMENT.md) for details.

## Contributing

1. Read the [review process](docs/review/README.en.md) and the [review checklist](docs/review/checklist.en.md). If you work with an AI coding tool, it will pick up [AGENTS.md](AGENTS.md).
2. Open an issue, or comment on an existing one, before starting larger changes.
3. Branch from `develop` and open your pull request against `develop`.
4. Before pushing, run the same checks CI runs, from the repository root:

   ```bash
   bash scripts/check_changed_files.sh "$(git merge-base origin/develop HEAD)"
   python3 scripts/check_pii.py --base "$(git merge-base origin/develop HEAD)"
   ```

**Language:**
- Issues, pull requests, and reviews can be in Chinese or English. Reviewers reply in the language of your PR description.
- Commit messages use English [Conventional Commits](https://www.conventionalcommits.org/), for example `fix(tasks): keep recruitment open after approval`.

**CI:** every pull request must pass a single required check, `ci-ok`. It covers formatting, personal-data scanning, secret scanning, accessibility linting, type checks, tests, and a production build. CI messages are in Chinese and English, and the [review process](docs/review/README.en.md#when-ci-fails) explains how to fix each failure.

**Not only code:** design, documentation, translation, testing with real users, and accessibility reviews all count as contributions. The [OpenRD community repository](https://github.com/OpenRDHub/community) has guides in Chinese and English, and [community discussions](https://github.com/orgs/OpenRDHub/discussions) are open to everyone.

## Reporting security issues

Please **don't** open a public issue for a security problem. Use **Report a vulnerability** on this repository's [Security tab](https://github.com/OpenRDHub/OpenRD-CollabPlat/security) to reach the maintainers privately.

## License

[MIT](LICENSE)
