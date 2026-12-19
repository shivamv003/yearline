# Threat model

Inputs, filenames, generated text, cookies, browser requests and uploaded calendar properties are untrusted. The machine owner, database operator and configured model provider are trust boundaries.

Demo credentials are public. They let anyone start a new review and provide no identity verification. Each sign-in issues a fresh random session cookie. Tabs in the same browser profile share the review. Sign out before handing a shared device to someone else. Signing out deletes the current review and invalidates its cookie.

| Threat | Control | Residual risk |
|---|---|---|
| Instructions hidden in uploads or notes | Delimited escaped JSON data, separate system instructions, no arbitrary tools, bounded read-only query schema, Pydantic validation, server-side ID checks | A plausible but wrong interpretation can still cite a real source. Review source links. |
| Private details in a public story | Independent public tagging and synthesis, public evidence filter, version flags, omission counts, normalized token sequences, distinctive names and numbers, one filtered retry then denial | Paraphrases and aliases may evade matching. Common names may block sharing. Read the preview before distribution. |
| Hostile or expensive uploads | JSON body limit, fixed lengths, ten files, 1 MB each, record and field caps, extension and byte checks, sanitized names, no archive extraction, no remote calendar lookups, no file execution | Binary sniffing is heuristic. Reverse proxies should enforce equivalent limits. |
| Cross-session access or request forgery | Random 256-bit HttpOnly SameSite Strict cookie, hashed database key, session-scoped queries, explicit origin allowlist, JSON writes and per-IP/session rate limits | A stolen cookie grants access. Use TLS, SECURE_COOKIE=true and private browser profiles. |
| Script and formula injection | React text nodes, strict CSP, escaped Markdown and HTML, no user-controlled HTML insertion. A tested safe_cell helper guards spreadsheet strings. CSV is import-only. | An exported file is outside the service’s control. |
| Credential or log disclosure | Server-only SecretStr settings, Docker build allowlist, disabled request URL logging, generic errors, model usage metrics without prompt text | Protect host logs, environment and database files. Database content is not encrypted by the application. |
| Data retention | Delete removes database rows and cookie. A TTL check denies expired access immediately. A ten-minute sweep and startup cleanup remove expired rows. | Deletion cannot retract downloads, forwarded text, backups or data already processed by a provider. |
| Cost and concurrency abuse | Bounded concurrent requests, timeouts, backoff, cached tags and aggregates, estimated session budget, revision checks | Anonymous visitors can acquire new sessions. Enforce global limits at the provider and deployment edge. |

For Gemini, even private records may be sent for personal analysis. Public means eligible for a story. It does not publish a record. Check consent and provider terms before importing sensitive or team material.
