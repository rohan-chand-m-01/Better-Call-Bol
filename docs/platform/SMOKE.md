# Local smoke checks

Run in the repository root with the virtual environment active. Set PRESENTER_TOKEN in the process environment or local .env. The following Python snippet changes one fact in a fresh fixture case. Use reset before and after.

```python
from dotenv import load_dotenv
import os, uuid, httpx
load_dotenv('.env')
with httpx.Client(base_url='http://127.0.0.1:'+os.getenv('PORT','8000')) as c:
    c.post('/api/login',json={'token':os.environ['PRESENTER_TOKEN']}).raise_for_status()
    d=c.get('/api/case').json()
    assert d['engine_mode']=='fixture'
    body=dict(run_id=d['case']['run_id'],revision=d['revision'],event_id=uuid.uuid4().hex,
              payload={'field':'deadline_in_minutes','value':'15'})
    path='/api/manual/customer/save_fact'
    r=c.post(path,json=body).raise_for_status().json()
    assert r['status']=='NEEDS_READBACK'
    assert c.post(path,json=body).json()==r
    print(c.get('/api/case').json()['case']['deadline_local'])
```

## Synthetic provider examples

Run `python -m pytest -q tests/test_platform.py -k transport` for credentialed mock requests without a paid session. During authorized real testing use the matching agent bearer and the actual minted session_ref. Example bodies in route order follow.

```json
{"session_ref":"demo-c-1","field":"deadline_in_minutes","value":"15"}
```
```json
{"session_ref":"demo-c-1","mode":"compare","choice":"NONE"}
```
```json
{"session_ref":"demo-c-1","offer_id":"of-example","choice":"OMIT_STARTER","intent":"explicit_choice"}
```
```json
{"session_ref":"demo-c-1","reason":"USER_REQUEST"}
```

These correspond to /tools/save_fact, /tools/get_options, /tools/confirm_choice and /tools/request_human. The sample IDs are intentionally unusable. A representative first reply follows.

```json
{"status":"NEEDS_READBACK","spoken_text":"So, by 1 PM. Is that right?","offer":null,"receipt":null,"missing_fields":[],"reason_codes":[],"needs_fresh_confirmation":false}
```

To resume, save field context with value read. Omit event_ref unless a verified upstream supplies it. A stable provider identifier is scoped to the bound session. The optional seq:2 form is reserved for a trusted ordered upstream. No Bolna ordering guarantee is assumed. Without ordering metadata the server can only order arrivals and deduplicate unchanged facts. Use the same event reference for an exact retry.
