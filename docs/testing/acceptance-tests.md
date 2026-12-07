# Staging acceptance tests

Task Reminder Bot 2.0 passed **15 of 15 manual acceptance scenarios** on December 4–5, 2026. Staging used the Telegram Bot API, one local Python process, and a hosted Supabase PostgreSQL database. The scenarios covered private chats, isolation between two Telegram accounts, and group command restrictions.

## Manual coverage

| Area | Result |
| --- | --- |
| Task management | Creation, listing, editing, completion, and removal worked in a private chat. |
| Reminder persistence and delivery | Scheduled reminders were saved and delivered through Telegram. |
| Guided conversation | The command opened a guided conversation. `/cancelar` ended it before task creation. |
| Invalid time (BUG-001) | `/lembrar Homologação às 99h` returned a Portuguese validation message with valid time examples. |
| Recovery after interruption | A reminder became due while the Python process was stopped and was delivered after restart. |
| Reminder cancellation | A reminder cancelled before delivery produced no later message in the tested scenario. |
| Account isolation | Listing and editing remained scoped to each Telegram account. |
| Group restrictions | Commands issued in a group directed task operations to private chats. |

## Automated tests

| Environment | Result |
| --- | --- |
| Local Python suite | 62 tests passed. The real Data API test was skipped because a disposable Supabase stack was unavailable. Ruff lint and formatting, dependency consistency, and both dependency audits passed. |
| [GitHub Actions](https://github.com/omarceloandradee/task-reminder-bot/actions/runs/47474136207) | Windows and Ubuntu each passed 62 tests. The disposable Supabase job passed the clean-install and legacy-upgrade migration checks and one real Data API integration test. |

The BUG-001 regression tests simulate Telegram and persistence. They cover direct and guided entry, including a network failure on the first validation reply. The tests verify that the warning remains specific, invalid input triggers no write, and a subsequent valid guided submission reaches the persistence layer.

The real Data API integration test runs against disposable Supabase and covers concurrent claims, lease recovery, stale acknowledgements, and retry timing. See the [Validate workflow](../../.github/workflows/ci.yml) for the test configuration.

## Known limitations

- The supported topology uses one bot process, as used in staging.
- Delivery timing depends on the polling interval and API availability. Reminders past the configured grace window expire.
- An interruption after Telegram accepts a message and before PostgreSQL records the result can lead to duplicate delivery after the reservation expires.
- Cancelling a reminder prevents a future send attempt. A request already in flight can still reach Telegram.
