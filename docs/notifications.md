# Telegram and notification reliability

## Publication vs delivery

```
agent result
   | 1. retrieve + validate
   | 2. persist report row (stable ID, checksum, revision)
   | 3. assign authenticated URL https://DOMAIN/reports/{report_id}
   | 4. same DB transaction: insert notification_outbox intent
   v
notification worker
   | 5. send Telegram recap with "Read full report" URL button
   | 6. record status + Telegram message ID (or error/ambiguous)
   v
published report remains available even if delivery fails
```

- A Telegram failure never reruns the agent.
- `notification_outbox.dedupe_key` is stable (for example
  `report:{report_id}:telegram:{chat_id}:revision:{revision}`). Report
  publication and intent creation are atomic; retries reuse the intent.
- Delivery is **at-least-once**, not exactly-once. If a network failure happens
  after Telegram accepts a message, a retry can duplicate it. Chosen handling:
  explicit `429`/`5xx` responses are retried with backoff (respecting
  `retry_after`); an ambiguous transport failure is recorded as `ambiguous` and
  may be retried with a bound, with the duplicate risk visible to the operator.
- `notify_on` on the schedule controls triggers; `no_new_results` messages are
  suppressed by default and configurable.

## One bot per service instance, shared code

- Each configured service instance (for example `research-radar-theory` and
  `research-radar-general`) gets its own bot identity, even when both use the
  same agent type/image. Each bot token is stored in a mounted secret file (not
  in config/database/logs); `telegram_bots` records the bot username and a
  secret reference. Shared notification code maps
  `service instance -> bot identity -> token file`.
- Bot commands are deterministic and call the same platform domain services and
  authorization rules as the dashboard:
  - `/latest` — latest report link/recap for this service
  - `/status` — service and last-run status
  - `/run` — trigger a manual run
  - `/pause`, `/resume` — pause or resume the service's schedule
  - `/settings` — show/link notification and config settings
- Incoming updates are deduplicated by `(bot_service_id, update_id)` per
  `telegram_updates`. Polling offset is persisted in `telegram_bot_state`.
  Long polling is the initial choice; if webhooks are used later, verify the
  secret token on every request.

## Pairing and authorization

1. An authenticated dashboard user requests a short-lived, single-use pairing
   code (for example 10 minutes), stored only as a hash in
   `telegram_pairing_codes` for a specific service instance.
2. The user sends the code to that service's bot.
3. The bot binds `(service_id, telegram_chat_id, telegram_user_id, user_id)` in
   `telegram_bindings` only if the code is valid, unused, unexpired, and the
   service instance matches.
4. Never authorize the first arbitrary person who messages a bot. Only active
   allowlisted bindings may use commands or receive recaps.

## Recaps

- Short recap from the report envelope (max 600 chars) with an inline URL button
  labelled “Read full report” pointing to the authenticated report page.
- Show partial coverage honestly (for example “Partial: 1 source failed”).
- The report page requires authentication; a secret-looking URL is not access
  control.
- A bot for an instance only sends that instance's recaps and controls that
  instance's runs/schedule; it never sees another instance's data.

## Telegram limits and pricing (checked 2026-12-15)

From official Telegram docs (`core.telegram.org/bots/api` and
`core.telegram.org/bots/faq`):

- Message text length: 1–4096 characters after entity parsing.
- Inline `callback_data`: 1–64 bytes. The report button uses a URL button, not
  callback data.
- Official FAQ: by default bots can message users at no cost, with limits of
  about 1 message/second per chat, 20 messages/minute in a group, and about 30
  messages/second for bulk notifications. Paid broadcasts are optional and not
  needed for ordinary personal bots.
- Personal recap usage is expected to fit the free tier; hosting the machine and
  any model costs are separate.
