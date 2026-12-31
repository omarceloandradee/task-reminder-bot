# Task Reminder Bot 2.0

I built this Telegram bot to manage tasks and reminders with Portuguese commands. It parses time expressions such as `amanhã às 09:30` without an AI model. PostgreSQL stores tasks and reminder delivery state so eligible reminders can resume after a restart.

[Open the bot on Telegram](https://t.me/AutomatedTaskReminder_Bot)

## Commands

Task commands run in private chats. Enter `/add`, `/lembrar`, `/remover`, `/concluir`, or `/editar` without arguments to open a guided conversation. Use `/cancelar` to end the conversation.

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

Task numbers are stable database references across pagination, restarts, and changes to other tasks.

The parser accepts expressions such as `às 15h`, `às 15h30`, `amanhã às 09:30`, and `daqui a 15 minutos`. A clock time without a day resolves to its next occurrence in the configured time zone. Relative intervals range from one minute to 365 days. The parser rejects incomplete times, multiple scheduling expressions, ambiguous or nonexistent local times, and descriptions outside the 1–500 character limit.

## Architecture

The application runs on Python 3.13 and uses python-telegram-bot for long polling, APScheduler through JobQueue for periodic delivery, and the Supabase Data API for asynchronous PostgreSQL access.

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
tests/integration/        Simulated Telegram and HTTP tests, plus a real Data API test
tests/database/           SQL assertions and synthetic legacy fixture
docs/testing/             Staging acceptance and test evidence
.github/workflows/        Python and disposable Supabase validation
```

## Local setup

Local development requires Python 3.13, Docker, and Node.js with npm. The database commands use Supabase CLI 3.5.0.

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

`npx --yes supabase@3.5.0 db reset` erases and rebuilds the **disposable local** database from the versioned migrations. Before migrating an existing database, compare its schema with the baseline and rehearse the upgrade on a sanitized copy.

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

- **Persistence.** PostgreSQL stores tasks and delivery state before the bot confirms registration. Deadlines use `timestamptz`, and delivery state is tracked separately from task status. The repeating job claims eligible reminders in batches, including reminders that became due during downtime.
- **Idempotent creation.** A unique source chat and message pair deduplicates task creation. Removal clears the description, due time, and delivery metadata while retaining the identifiers needed for ownership and deduplication.
- **Reservations.** A PostgreSQL row lock and an attempt-specific UUID let the worker reserve a due reminder atomically. Abandoned reservations can be reclaimed after 120 seconds within the delivery window and attempt budget. A stale token cannot acknowledge a newer reservation.
- **Retries and expiry.** Network errors use exponential backoff. Telegram `RetryAfter` persists the reminder's next eligible attempt and temporarily pauses the worker. Permanent errors stop retries, and outstanding reminders expire after the grace window.
- **Legacy data.** The v1 migration preserves reminders with existing deadlines in the `legacy` state. These reminders require an explicit schedule and destination before delivery. Use `/editar <número> --lembrete ...` to set both.

## Operational limits

- Run one bot instance per deployment. The process serializes edits, completion, removal, and outgoing sends.
- Delivery timing depends on the polling interval, queue backlog, and API availability.
- Duplicate delivery is possible when Telegram accepts a message and the process loses the connection or fails to persist the acknowledgement. A final attempt can be marked failed even if Telegram accepted it.
- Cancellation can prevent a new attempt. A send already in flight may still reach Telegram.

## Security

Interactive reads and mutations are scoped to the Telegram account that owns the task. Reminders are sent to the originating private chat. Migrations enable row-level security (RLS) and revoke table and RPC access from public API roles. The backend role has the table, sequence, and RPC permissions needed by the bot. A Supabase backend credential can bypass RLS and may grant broader project access, so keep it server-side in a dedicated project and rotate it if exposed. Application logs omit task descriptions, raw upstream errors, chat identifiers, and credentials.

## Verification

15 of 15 manual staging scenarios passed on December 4–5, 2026 using Telegram and hosted Supabase. Coverage included task management, opening and cancelling a guided conversation, delivery and recovery after restart, reminder cancellation, account isolation, group restrictions, and the invalid-time regression. The [acceptance test record](docs/testing/acceptance-tests.md) separates manual staging results from automated tests and their dependencies.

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

The default suite covers parsing, configuration, Telegram handlers with a simulated API, and persistence requests with an HTTP mock. GitHub Actions requires a separate real Data API test for concurrent claims, lease recovery, stale acknowledgements, and retry timing. To run that test locally, start a freshly reset **disposable Supabase stack**, set `TEST_SUPABASE_URL` to its loopback API URL and `TEST_SUPABASE_BACKEND_KEY` to its backend key, then run:

```bash
python -m pytest -q tests/integration/test_supabase_live.py
```

The CI workflow runs these PostgreSQL assertions against a fresh database and a synthetic legacy upgrade. Run the same sequence on a disposable stack:

```bash
docker exec -i supabase_db_task-reminder-v2-local psql -U postgres -d postgres -v ON_ERROR_STOP=1 < tests/database/reminder_checks.sql
npx --yes supabase@3.5.0 db reset --version 20261205013152
docker exec -i supabase_db_task-reminder-v2-local psql -U postgres -d postgres -v ON_ERROR_STOP=1 < tests/database/legacy_fixture.sql
npx --yes supabase@3.5.0 migration up
docker exec -i supabase_db_task-reminder-v2-local psql -U postgres -d postgres -v ON_ERROR_STOP=1 < tests/database/legacy_checks.sql
```

The requirements files pin direct and transitive versions with hashes. When updating dependencies, regenerate the locks with `uv pip compile --universal --python-version 3.13 --generate-hashes`, compiling `requirements.in` first and using `-c requirements.txt` for `requirements-dev.in`. Re-run both dependency audits and the suite.

Use automatic restarts and one replica per deployment. Monitor database availability, failed or expired deliveries, and delivery lag. Use a dedicated Telegram token and Supabase project for each environment.

## License

The repository is public. I have not assigned a project-wide reuse license.
