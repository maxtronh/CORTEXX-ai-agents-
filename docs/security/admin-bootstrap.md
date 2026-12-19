# Initial administrator bootstrap

The application does not create an administrator during public registration. Create the first administrator through this one-time operator command instead.

## Requirements

- Run from the AI-engine environment with the same `DATABASE_URL` used by the API.
- `DATABASE_URL` must point to PostgreSQL.
- Database migrations must already be applied.
- Run only from a trusted operator shell. The password is requested interactively and is not accepted as a command-line argument or environment variable.

## Run

```bash
python scripts/bootstrap_admin.py
```

The command takes a PostgreSQL transaction-scoped advisory lock, checks that no administrator exists, and creates exactly one initial administrator. Concurrent invocations are serialized. Once an administrator exists, subsequent invocations fail closed; there is no public HTTP bootstrap endpoint.

After creation, sign in through the normal authentication endpoint. Protect the operator environment and database credentials as production secrets. For administrator recovery, use a separately reviewed database-operations procedure rather than reopening bootstrap.
