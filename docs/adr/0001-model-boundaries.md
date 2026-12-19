# Decision 1 · Typed model boundary

Accepted. A single async provider protocol takes a task-specific Pydantic schema and bounded context. Each versioned prompt maps to one schema in the task registry. Gemini uses structured JSON generation. Tests use an offline implementation and a mocked provider transport.

The model interprets context, chooses a read-only metric and proposes text. Application code owns calculations, ID assignment, validation, version choice, visibility, scheduling and persistence. The extra routing call adds latency and makes arithmetic independently testable.
