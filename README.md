# Task Reminder Bot

A Telegram bot for capturing personal tasks and scheduling reminders in Portuguese. You can add a task while you are already in Telegram, list it later by its permanent number, and receive a reminder without keeping a separate app open.

The bot runs on Python 3.13 with python-telegram-bot, APScheduler through JobQueue, and Supabase PostgreSQL. Reminder phrases are processed by a deterministic parser.

## Commands

Use these commands in a **private chat** with the bot. For add, remind, remove, complete, and edit, omitting the arguments opens a guided conversation. An operation in progress can be cancelled with `/cancelar`.

| Command | What it does |
| --- | --- |
| `/start` | Shows the available commands. |
| `/add Revisar o relatório` | Adds a task without a reminder. |
| `/lembrar Reunião amanhã às 09:30` | Adds a task with a reminder. |
| `/listar` or `/listar 2` | Lists five tasks per page, newest references first. |
| `/concluir 42` | Completes task 42 and cancels any pending delivery. |
| `/editar 42 Revisar o relatório` | Updates the description while preserving the existing schedule. |
| `/editar 42 --lembrete Revisar o relatório daqui 2 horas` | Sets a new schedule on a pending task. |
| `/editar 42 --sem-lembrete` | Clears the schedule while keeping the task. |
| `/remover 42` | Removes task 42 from the list and cancels delivery. |
| `/cancelar` | Ends the current conversation. To cancel a saved reminder, use `/editar 42 --sem-lembrete`. |

The number in the list is a permanent database reference. Pagination, restarts, and the deletion of other tasks leave that reference valid for the same task.

The parser accepts forms such as `às 15h`, `às 15h30`, `amanhã às 09:30`, `daqui 2 horas`, and `daqui a 15 minutos`. A clock time without a day means the next occurrence in the configured time zone. Relative intervals must be from one minute to 365 days. The parser rejects incomplete times, multiple scheduling expressions, ambiguous or nonexistent civil times, and descriptions outside the one-to-500-character limit.

## Architecture

```mermaid
flowchart LR
    TG[Telegram Bot API] -->|long polling| App[Python application]
    App --> Handlers[Command and conversation handlers]
    Handlers --> Parser[Deterministic time parser]
    Handlers --> Service[Async task service]
    App --> Queue[JobQueue: one repeating job]
    Queue --> Delivery[Reminder delivery service]
    Delivery --> Service
    Service -->|Supabase Data API| DB[(PostgreSQL)]
    Delivery -->|sendMessage| TG
```

```text
main.py                   Application and Telegram lifecycle
config.py                 Environment and reminder policy
bot/handlers/             Portuguese commands and conversations
bot/models/               Task and delivery types
bot/services/             Parser, async persistence and delivery
supabase/                 Local configuration and versioned migrations
tests/unit/               Parser and settings tests
tests/integration/        Mocked API tests and opt-in real Data API test
tests/database/           SQL assertions and synthetic legacy fixture
.github/workflows/        Python and disposable Supabase validation
```

## Local setup

Use Python 3.13. The project was verified locally with Python 3.13.17 on Windows. A separate CI workflow is configured for Python 3.13 on Linux and Windows. The local database setup uses Docker and Supabase CLI 3.5.0. The commands below invoke the pinned CLI with Node.js/npm.

### Windows (PowerShell)

```powershell
git clone https://github.com/omarceloandradee/task-reminder-bot.git
Set-Location task-reminder-bot
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.txt
Copy-Item .env.example .env
```

### Linux

```bash
git clone https://github.com/omarceloandradee/task-reminder-bot.git
cd task-reminder-bot
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
cp .env.example .env
```

### Telegram and database

1. Open [@BotFather](https://t.me/BotFather) in Telegram, create a dedicated development bot with `/newbot`, and copy its token into `TELEGRAM_BOT_TOKEN` in your local `.env`.
2. Start Docker and run `npx --yes supabase@3.5.0 start` from this repository. The local stack applies the versioned migrations on a fresh database. This configuration uses PostgreSQL 17.
3. Run `npx --yes supabase@3.5.0 status` locally. Set `SUPABASE_URL` to the local API URL and `SUPABASE_KEY` to the local backend secret or service-role key. Keep both keys and bot tokens out of source control and shared output.
4. Start the bot with `.venv\Scripts\python.exe main.py` on Windows or `python main.py` in the activated Linux environment. Send `/start` to it in Telegram.

The CLI command `npx --yes supabase@3.5.0 db reset` rebuilds the **disposable local** database from migrations and erases its contents. Use it only for a local database you intend to reset. For a future migration of an existing database, first compare its schema with the baseline and test a sanitized copy locally.

### Environment variables

| Variable | Required / default | Rules |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | Required | Token issued by BotFather. |
| `SUPABASE_URL` | Required | HTTPS origin or HTTP on loopback. Typical local value is `http://127.0.0.1:54321`. |
| `SUPABASE_KEY` | Required | Backend secret or service-role key for the bot's database. |
| `BOT_TIMEZONE` | `America/Sao_Paulo` | IANA time zone for parsing and display. |
| `REMINDER_INTERVAL_SECONDS` | `15` | Polling interval from 1 to 300 seconds. |
| `REMINDER_GRACE_HOURS` | `24` | Eligibility window after the original due time, from 1 to 168 hours. |
| `REMINDER_MAX_ATTEMPTS` | `3` | Delivery reservations per reminder, from 1 to 10. |

## Reliability and data model

- PostgreSQL stores the task and its delivery state before the bot confirms registration. The repeating JobQueue job starts shortly after initialization and claims work in batches. Restarting the app keeps due reminders eligible while they are within the configured grace window.
- A task has a UUID, a permanent numeric reference, a Telegram owner, a delivery chat, and immutable source message identifiers. The unique source pair makes creation idempotent across retries, including after removal. Removal clears the description, due time and delivery metadata. It retains a tombstone with the minimum identifiers used for deduplication and ownership.
- The database stores the deadline as `timestamptz` and tracks delivery separately from task status. Delivery can be absent, legacy, pending, reserved, sent, expired, failed or cancelled. A row imported from the v1 schema with an existing deadline is preserved as legacy. Use `/editar <número> --lembrete ...` to provide a fresh schedule and destination.
- A claim atomically selects and reserves a due row using a row lock and an attempt-specific UUID. An abandoned reservation becomes reclaimable after 120 seconds while its delivery window and attempt budget allow. A stale consumer cannot finish a newer reservation.
- Network failures use exponential backoff. Telegram `RetryAfter` sets that reminder's next permitted attempt persistently and pauses the running worker temporarily. Permanent errors stop retries. After the grace window, an outstanding reminder is marked expired. A crashed final attempt can end in failure even if Telegram accepted it.
- **Duplicate delivery is possible.** Telegram can accept a message just before the process loses the connection or fails to record the result. After the reservation expires, the next attempt may deliver another copy. Delivery timing is approximate and depends on the polling interval, queue backlog, and API availability.
- The supported deployment uses **one continuously running instance**. Edits, completion, removal and outgoing sends are serialized within that process. An operation applied before a new attempt prevents the old schedule from being sent. A network request already in progress may reach Telegram before cancellation completes.

## Staging acceptance

The project owner confirmed **15 of 15 manual acceptance scenarios** between December 4 and 5, 2026, using Telegram and a hosted Supabase staging database. The checks covered task management, starting and cancelling a guided conversation, reminder delivery and recovery after restart, reminder cancellation, isolation between two Telegram accounts, and group restrictions. The invalid-time regression was retested in Telegram. See the [acceptance test record](docs/testing/acceptance-tests.md) for the scope, automated evidence, and known limitations.

## Security

Task operations use the Telegram user ID as owner and the originating private chat as destination. Every interactive read and mutation is owner-scoped. The migrations enable RLS, deny direct access to the public API roles, and grant the backend role only the operations required by the application for this table, its identity sequence and its RPCs. The Supabase backend credential itself can bypass RLS and may have broader access within its project. Keep this server-only credential in a dedicated project and rotate it if exposed. Application logs omit descriptions, raw upstream errors, chat identifiers and credentials.

## Verification

Install the development lock in the virtual environment, using `.venv\Scripts\python.exe` in place of `python` on Windows if the environment is not activated.

```bash
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip check
python -m ruff check .
python -m ruff format --check .
python -m pytest -q
python -m pip_audit --require-hashes -r requirements.txt
python -m pip_audit --require-hashes -r requirements-dev.txt
```

The default suite exercises the parser, configuration, Telegram handlers through a simulated Telegram API, and persistence queries through an HTTP mock. The real Supabase test is optional locally and required in its GitHub Actions job. It checks concurrent claims, abandoned leases, stale acknowledgements and retry timing. To run it, start a freshly reset **disposable local** Supabase stack, set `TEST_SUPABASE_URL` to its loopback API URL and `TEST_SUPABASE_BACKEND_KEY` to its local backend key, then run:

```bash
python -m pytest -q tests/integration/test_supabase_live.py
```

On a disposable Supabase stack, PostgreSQL assertions can also run through the container's `psql`. The following shell example checks a fresh database and then exercises the synthetic legacy upgrade. The same sequence is configured in the CI workflow.

```bash
docker exec -i supabase_db_task-reminder-v2-local psql -U postgres -d postgres -v ON_ERROR_STOP=1 < tests/database/reminder_checks.sql
npx --yes supabase@3.5.0 db reset --version 20261205013152
docker exec -i supabase_db_task-reminder-v2-local psql -U postgres -d postgres -v ON_ERROR_STOP=1 < tests/database/legacy_fixture.sql
npx --yes supabase@3.5.0 migration up
docker exec -i supabase_db_task-reminder-v2-local psql -U postgres -d postgres -v ON_ERROR_STOP=1 < tests/database/legacy_checks.sql
```

The requirements files pin direct and transitive versions with hashes. When updating dependencies, regenerate the locks with `uv pip compile --universal --python-version 3.13 --generate-hashes`, compiling `requirements.in` first and using `-c requirements.txt` for `requirements-dev.in`. Re-run both dependency audits and the suite.

If you deploy the bot later, use a process with automatic restarts, one replica, and monitored database availability, failed or expired deliveries, and delivery lag. Use a dedicated Telegram token and Supabase project for each environment.
