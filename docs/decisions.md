# Decision log

Append-only. Newest at the bottom. Each entry: date, decision, why.

## 2026-12-29 — Count usage once per request in a session (#2)

Keep request IDs with the session so later content blocks still update tool
details without adding usage, even after a restart. This costs one ID per
request. Count records without IDs individually to avoid merging unrelated
requests. Rebuild older snapshots once because their totals can include duplicates.
