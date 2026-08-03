Integration Login Test
======================

Quick examples to verify the `{ code, pin }` login endpoint after running the backend locally.

1) Using `curl` (replace host if needed):

```bash
curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"code":"F1","pin":"123456"}' | jq
```

2) Using the Python helper (requires `httpx` from `requirements.txt`):

```bash
python scripts/integration_login_test.py --code F1 --pin 123456
```

Notes
- Ensure the backend is running (e.g. `uvicorn main:app --reload --host 0.0.0.0 --port 8000`).
- If you created a fellowship or cell during seeding or via the admin UI, use the `login_code` shown in the confirmation modal.
- Default PIN for created leaders is `123456` (change in code if you customized it).
