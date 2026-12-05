# Task Reminder Bot 2.0 staging acceptance

The project owner confirmed that **15 of 15 manual scenarios passed** in staging between December 4 and 5, 2026. The environment used the real Telegram Bot API, a locally running Python process, and a hosted Supabase PostgreSQL database. The checks used private conversations, two Telegram accounts for isolation checks, and a group for the restriction check.

## Manual coverage

The table groups the reported scenarios by behavior.

| Area | Confirmed behavior |
| --- | --- |
| Task management | Tasks could be created, listed, edited, completed, and removed. |
| Reminder persistence and delivery | The bot saved reminders and delivered them through Telegram. |
| Guided flow initiation and cancellation | The bot opened the guided conversation, and `/cancelar` ended the operation in progress. |
| Invalid time (BUG-001) | Retesting `/lembrar Homologação às 99h` produced a Portuguese validation message with examples of valid times. |
| Recovery after interruption | A reminder became due while the Python process was stopped and was recovered and delivered after restart. |
| Reminder cancellation | A reminder cancelled before delivery produced no later message in the tested scenario. |
| Account isolation | A second Telegram account could neither view nor edit the first account's tasks. |
| Group restrictions | Task operations were restricted to private chats when invoked in a group. |

## Automated evidence

The local Pytest run passed 62 tests, with the real Data API case skipped because it requires a disposable Supabase stack. Ruff lint and formatting, dependency consistency, and audits of both requirements locks passed.

The BUG-001 regression tests cover the direct and guided Telegram command flows, with and without a simulated network failure on the first validation reply. They verify that the correction keeps the validation message available, rejects the invalid input before persistence, and accepts a subsequent valid reminder. The automated guided-flow case verifies creation through to persistence using simulated dependencies. The manual guided-flow result covers opening and cancelling the conversation.

The [Validate workflow](../../.github/workflows/ci.yml) runs the Python checks on Windows and Linux. A separate job exercises migrations and the real Data API against a disposable Supabase instance. Manual acceptance and CI use separate environments.

## Known limitations

- The supported topology uses one bot process. Staging acceptance covered that topology.
- Delivery timing depends on the polling interval and API availability. Reminders past the configured grace window expire.
- An interruption after Telegram accepts a message and before PostgreSQL records the result can lead to duplicate delivery after the reservation expires.
- Cancelling a reminder prevents a future send attempt. A request already in flight can still reach Telegram.
