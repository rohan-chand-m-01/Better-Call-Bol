# Better Call BOL

Three sides. One resolution.

A local projector and private operator desk for a fictional prepaid food order. Three sequential speakers share BOL-104. The engine owns terms and decisions. SQLite stores the resulting state and simulated settlement. See [the two-minute demo](DEMO.md) and [platform handoff](docs/platform/HANDOFF.md).

## Start from the repository root

Use Python 3.11+ with SQLite 3.37+, Node 24 and npm. The first setup needs internet access for packages. No voice credentials are needed for the two rehearsals.

Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python scripts/start.py --fixture
```

Linux or macOS

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/start.py --fixture
```

Open [the desk](http://127.0.0.1:8000). Choose **Presenter** and paste the terminal's temporary operator token privately. If you configured PRESENTER_TOKEN, use that value instead. Open a second window without the panel for projection. Reset once before rehearsal. The startup command installs the locked frontend dependencies when missing, builds the SPA and serves it on loopback. Use --skip-build for an existing offline build.

To change ports set PORT in .env and add the exact local URL to ALLOWED_ORIGINS. For development, run `python -m uvicorn backend.app.main:app --no-access-log` and `npm --prefix frontend run dev` separately. Vite proxies /api to 8000 by default. Export PORT in the Vite shell and pass --port to Uvicorn if using a different port.

## Configuration and trust boundaries

Copy .env.example to .env only if needed. Keep it private.

- ENGINE_MODE defaults to real and requires backend/app/domain/engine.py with initial_state, apply_command and project_case. Use `python scripts/start.py` after integration. There is no import fallback. Fixture mode requires APP_ENV=development, forces the isolated .runtime/fixture.sqlite file and supports only the two guided settlement scripts. Changes outside those recordings can require a reset. Never use fixtures for acceptance.
- Set DATABASE_PATH outside frontend and its dist directory. Use the same file for both real-mode servers. Reset closes sessions and starts a new run. To erase local test history stop both processes, verify the selected database and run `python scripts/purge.py fixture --confirm` or replace fixture with real. This cannot erase provider records or backups.
- Use a random PRESENTER_TOKEN of at least 16 characters. Authentication creates a four-hour HttpOnly SameSite Strict cookie. Use a single private app worker. The login is for loopback demonstration only. Never forward that port.
- VOICE_MODE defaults to off. For authorized real tests set live, BOLNA_API_KEY, the three BOLNA_*_AGENT_ID values and separate random TOOL_SECRET_CUSTOMER, TOOL_SECRET_RESTAURANT and TOOL_SECRET_RIDER values of at least 16 characters. Keep every key distinct. Set PUBLIC_TOOL_BASE_URL for the agent configuration. See the other developer's bolna/ and docs/agentic/ after integration.
- Expose only `python -m uvicorn backend.app.main:tools --host 127.0.0.1 --port 8011 --no-access-log` through a restricted HTTPS tunnel. Permit GET /healthz and the four authenticated POST paths below. Disable request capture and body logging. Check /api/case and /api/login are inaccessible from the tunnel. No wildcard CORS. Keep secrets out of query strings.
- In the agent dashboard bind the corresponding bearer header and forward user_data.session_ref into the flat tool payload. Verify it on a synthetic call before use. If unavailable, stay manual. The reference alone cannot authorize a tool. Do not invent a provider event ID. See [Bolna Web Call](https://www.bolna.ai/docs/developer-resources/sdks/web-call), [context variables](https://www.bolna.ai/docs/prompting/using-context) and [custom functions](https://www.bolna.ai/docs/tool-calling/custom-function-calls).

## API

| Route | Access and body |
| --- | --- |
| GET /healthz and /api/case | Health or read-only case, timeline, server_now_s, revision and engine_mode |
| POST /api/login | JSON token. GET /api/operator checks the cookie |
| POST /api/demo/{reset,advance,seed-partners,delay,inject} | Operator envelope. Payload is empty except minutes 1 or 5 for advance and boolean delayed for inject |
| POST /api/manual/{role}/{action} | Operator envelope and one BOL/1.0 payload |
| POST /api/bolna/session/{role} and /api/end | Operator cookie and run_id. Server chooses agent and correlation |
| POST /tools/{save_fact,get_options,confirm_choice,request_human} | Agent bearer, session_ref and flat payload. Only customers can compare and confirm |

Operator envelopes contain run_id, revision, event_id and payload. Read the current revision before each new command. Retry with the exact original body. 409 means stale data or changed content for a key. 401/403 means authentication or scope failed. 422 means invalid input. Domain rejections are ordinary typed replies. See [examples](docs/platform/SMOKE.md).

```text
GATHERING → OFFERED → AWAITING_CONFIRMATION → CHECKING → RESOLVED
    ↑                    ↓                       ↓
    └── changed facts ───┴──── revised terms ────┘
Unresolved cases → REVIEW
Reset → new run → GATHERING
```

Only the engine determines transitions. Each write uses BEGIN IMMEDIATE and a fresh connection. Sessions bind one source, role and run. Commands retain structured observations, supersession links, offers and consent replies. The run snapshot contains the order and effective facts. A transaction stores the safe timeline, any review, unique resolution and optional positive simulated refund. The database enforces integer paise totaling 48000. GET only projects. Story time starts at 12:45 IST on 19 December 2026. Offer lifetime uses independent UTC seconds.

## Verify

Use the virtual environment's Python. Start the fixture server before browser tests. Use a disposable local database for testing. Browser tests reset the demo.

```sh
python -m pytest -q tests/test_platform.py
python -m ruff check --select E4,E7,E9,F backend/app/adapters backend/app/http_api.py backend/app/models.py backend/app/ledger.py scripts tests/test_platform.py
npm --prefix frontend run lint
npm --prefix frontend run build
cd frontend
npx playwright install chromium --only-shell
# Export PRESENTER_TOKEN and optional TEST_URL for the local server first
npm test
cd ..
python scripts/check_real.py
```

For PowerShell set $env:PRESENTER_TOKEN in the test terminal. In a POSIX shell use export. The final check requires real mode and the integrated engine. Transport tests use a fake mint client, disposable SQLite and deterministic recordings. No paid call is initiated.

The demo stores structured facts and safe summaries, no raw audio or transcripts. Provider logging, recordings and retention can differ. Review dashboard settings before testing. Spoken tool events cannot prove identity or that the entire readback was heard. No real payments, delivery dispatch, emergency dialing, live transfers, compensation, resale or legal certification. Future work includes audited identity, operator infrastructure, fraud controls and multilingual testing.
