# Business actions

The Business screen creates and reviews local invoice drafts and shows counts from the action ledger. A draft computes minor-unit line totals without issuing documents or accepting payments. Use the local OpenAPI documentation at `/docs` to create other structured project proposals. Review them in the UI or through the approval API before invoking execution.

| Operation | Provider | Owner configuration |
| --- | --- | --- |
| Email send | Gmail | User OAuth token scoped to send mail |
| Calendar creation | Google Calendar | Event-write scope and optional target calendar ID |
| Social publishing and scheduling | Mastodon | Approved HTTPS server origin and status-write token |
| Contact creation | HubSpot | Approved account with contact write permission |
| Issue creation | GitHub | Approved owner/repository and issue-write permission |
| Invoice review and report | Local SQLite | No external account |

External writes require both `network_tools_enabled` and `external_publish_enabled`. Define approved accounts in `config/integration-policy.json`. Each named entry contains `kind`, `credential_env`, `target` where required, and the allowed `projects`. Account kinds are `gmail`, `google-calendar`, `mastodon`, `hubspot` and `github`. Credential environment variable names begin with `INDUS_INTEGRATION_`. Set their values locally using the OS account or an approved credential store. Never commit credential values.

Each project proposal requires an idempotency key and a separate approval. A completed request returns its existing result. An interrupted or ambiguous remote write becomes uncertain and cannot be replayed. Reconcile it in the provider account before proposing a replacement. Mastodon accepts a future publishing timestamp at dispatch and holds the schedule on the provider after approval. No background publisher sends pending proposals.

These adapters were verified with HTTP fixtures only. No account was contacted and no email, post, event, contact or issue was created by integration tests. Reference the [Gmail send guide](https://developers.google.com/workspace/gmail/api/guides/sending), [Google Calendar event creation](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert), [Mastodon scheduled statuses](https://docs.joinmastodon.org/methods/scheduled_statuses/), [HubSpot contacts guide](https://developers.hubspot.com/blog/a-developers-guide-to-hubspot-crm-objects-contacts-object), and [GitHub issues API](https://docs.github.com/en/rest/issues/issues?apiVersion=2026-03-10).
