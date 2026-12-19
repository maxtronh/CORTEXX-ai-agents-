# TIMELORE AI — Phase 3: Identity Security Hardening

**Implementation branch:** `feat/durable-job-event-streams`  
**Dependency:** Consolidated engineering PR #40  
**Scope:** Identity security audit trail and live administrator privilege revalidation.  
**Status:** Implementation and automated CI verified. GitHub Actions run #563 passed all four required jobs on the current implementation head; manual review remains pending.

## 1. Existing controls preserved

The current identity service already provides:
- PBKDF2-SHA256 password hashing with 310,000 iterations and constant-time digest comparison;
- short-lived signed access tokens with issuer/audience support;
- hashed, rotating refresh tokens;
- refresh-token reuse detection that revokes all active sessions;
- password-change revocation of refresh sessions;
- Redis-backed, fail-closed rate limits for login, registration and refresh;
- PostgreSQL advisory-lock first-admin bootstrap.

This phase extends these controls rather than replacing them.

## 2. Changes in this phase

### 2.1 Security audit trail

Identity operations now write safe, structured records to the existing PostgreSQL `audit_events` table:
- account registration;
- successful and failed login;
- refresh rotation;
- refresh-token reuse detection;
- rejected unknown/expired refresh tokens;
- logout;
- password change and refresh-session revocation.

Audit records do not store passwords, raw access/refresh tokens, or raw email addresses for unknown-user login attempts. Unknown email identifiers are represented by an HMAC-SHA256 actor reference keyed with the configured JWT secret, preventing straightforward offline email dictionary recovery. Event details contain reason codes and non-secret metadata only.

### 2.2 Administrator privilege freshness

The administrator user-list endpoint now checks both:
1. the access token's administrator role claim; and
2. the current database account state, requiring an active user whose current role is still `admin`.

A previously issued administrator token therefore stops authorizing the endpoint after the account is demoted or disabled, rather than remaining effective for the full access-token lifetime.

## 3. Login and audit sequence

```mermaid
sequenceDiagram
  participant Client
  participant API as Identity API
  participant DB as PostgreSQL
  Client->>API: POST /login
  API->>DB: Find normalized email
  alt Valid active account and password
    API->>DB: Insert refresh session + login success audit
    DB-->>API: Commit
    API-->>Client: Access + refresh tokens
  else Invalid credentials
    API->>DB: Insert privacy-safe failure audit
    DB-->>API: Commit
    API-->>Client: Generic 401 response
  end
```

## 4. Administrator authorization sequence

```mermaid
flowchart TD
  A[Request admin endpoint] --> B[Validate signed bearer token]
  B --> C{Token role is admin?}
  C -->|No| D[403 Forbidden]
  C -->|Yes| E[Load current user from PostgreSQL]
  E --> F{Account active and current role admin?}
  F -->|No| D
  F -->|Yes| G[Return administrator resource]
```

## 5. Verification added

- Identity API tests assert audit records for registration, login success/failure, refresh rotation/reuse and logout.
- Tests assert audit details do not contain raw passwords or refresh tokens.
- A stale administrator token is rejected after the database role is demoted.
- Existing password-change and refresh-session tests remain in place.

## 6. Remaining M12 work

This phase does not claim identity hardening is complete. Remaining work:
- password reset and email verification with a configured transactional email provider;
- trusted-proxy-aware client identity for distributed rate limits;
- account lifecycle/admin mutation APIs with audited changes;
- explicit access-token revocation strategy for all sensitive operations;
- cookie/CSRF/CSP architecture decision before moving refresh tokens out of browser storage;
- MFA/passkey strategy and security review.

No email provider, production secrets, account credentials or external identity service has been configured by this change. Email workflows must not be enabled until delivery and abuse controls are configured.
