# BOL/1.0 platform handoff

Base ffae1291084b1c65ad81ad1f87e88df724cc6959. Local feat/bol-platform-ui publishes to Magnus by explicit owner request. No integration or merge performed.

## Integration seam

The platform imports backend.app.domain.engine and calls initial_state, apply_command and project_case with integer now_s. The engine owns its JSON snapshot, story clock, all eligibility, replies and safe projector fields. Tools receive only the reply. The adapter validates typed replies and blocks partner offers, receipts and resolutions. The UI displays engine option amounts without recomputing policy. Structured timeline entries use the local command row ID for public correlation. Provider event references stay private.

The agreed engine package is absent from this base. The observed Rohan tree uses backend/app/domain.py and contains overlapping platform files. Coordinate the module path and ownership before integrating. Keep one backend. Do not import the standalone recording into real mode. Set ENGINE_MODE=real, leave voice off, run python scripts/check_real.py and verify both traces before enabling voice. See [setup](../../README.md) and [smoke examples](SMOKE.md).

## Evidence and remaining work

- Nine platform tests cover both fixed traces, stale and duplicate events, dropped-response replay, expiry, reset, role authentication, injection, competing choices, failed totals, zero refund and fixture isolation. The mocked provider uses temporary credentials, synthetic sessions and a disposable database. No actual provider calls occurred.
- Chromium exercises both scripts through the bundled SPA, including panel reopening, stale consent, duplicate confirmation, offline state and layout at 1366×768, 1440×900 and 390×844. The phone layout scrolls vertically.
- The integrated suite is intentionally gated. Fixture mode fails the check and real mode currently reports missing domain/engine.py. Policy outcomes beyond the two traces require the integrated suite. Real-time 119/120 and story 10/11, cumulative estimate corrections, pickup conflicts, unsafe rider, re-entry, on-time and no-answer behavior must be checked there.
- The official SDK 3.2.0 exposes getSession and typed call events. Its type comments mention a freeswitch-session path while the [published web-call guide](https://www.bolna.ai/docs/developer-resources/sdks/web-call) and shared contract specify /web-call/session. The server uses the latter. Verify dashboard context propagation, session response shape, role isolation and expiry with an authorized live test. No live microphone, multilingual speech, silence prompt, barge-in, provider retention or tunnel verification is claimed.
- A role can resume with context/read. Sequential voice minting retires the previous voice binding. Manual role sessions belong to the operator cookie and current run. If ordering cannot be verified upstream, avoid concurrent tool delivery. A delayed, previously unseen call within the same session without an ordered identifier cannot be distinguished from a genuine later correction.
- The UI preserves a choice while the panel closes. Reset, session loss or page reload requires fresh presentation. Run a private operator window beside a clean projector window. Local credentials, SQLite, screenshots, dependencies and bundles are ignored.

For the live caller checklist, verify information-only requests and conditional cancellation leave settlement empty, a changed must-have removes the partial basket, two interruptions replace the deadline, ambiguous assent cannot settle, and a stale reply needs fresh consent. Verify cancel-only readback, duplicate receipts, disputed pickup, unanswered kitchen, private customer context, immediate human and allergy escalation, injection rejection, a single presence check after silence and an honest disconnected state. Record only synthetic, sanitized results.
