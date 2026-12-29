# Security Policy

## Supported Versions

Security fixes are actively maintained on the `main` branch targeting **Django 5.2 LTS** and **Python 3.12+**.

| Version / Branch | Supported |
| :--- | :---: |
| `main` (Django 5.2 LTS) | ✅ |
| Legacy Django 4.x commits | ❌ |

---

## Built-In Security Architecture

Classic Orchard implements defense-in-depth across authentication, multi-tenancy, financial data, and transport layers:

- **Authentication & Reset Hardening**:
  - `EmailOrUsernameBackend` enforces password verification across duplicate email records.
  - Password reset tokens are cryptographically random, SHA-256 hashed in storage, single-use, and expire after 1 hour.
  - Reset endpoints derive the target user exclusively from the hashed URL token (immune to `user_id` IDOR tampering) and avoid user enumeration.
  - Sign-out enforces `POST` with CSRF protection (`405` on `GET`).
- **API Token Security**: Bearer tokens (`APIToken`) are displayed only once upon issuance, stored exclusively as SHA-256 hashes, and can be revoked immediately.
- **Multi-Tenant Isolation**: All web views and `/api/v1/*` endpoints enforce tenant membership (`ActiveFarmMiddleware`, `_resolve_api_tenant`, `X-Farm-ID` authorization checks) and RBAC role checks (`can_manage_farm`, `can_manage_finance`, `can_manage_operations`).
- **PCI-Safe Card Storage**: Bank card numbers are automatically masked to `•••• •••• •••• XXXX` upon model save; full PANs are never stored in the database.
- **Production Hardening (`mysite/setting/prod.py`)**: Enforces `DEBUG=False`, HTTPS redirection, 1-year HSTS with preload, `HttpOnly`/`Secure`/`SameSite=Lax` cookies, `X-Frame-Options: DENY`, and `SECURE_CONTENT_TYPE_NOSNIFF=True`.

---

## Reporting a Vulnerability

If you discover a security vulnerability, **please do not open a public GitHub issue**.

Instead, report it privately via **GitHub Security Advisories** ("Report a vulnerability" in the repository's **Security** tab) with:

1. A clear description of the vulnerability and affected file(s) or endpoint(s).
2. Step-by-step reproduction instructions or a minimal proof of concept.
3. Any suggested remediation, if known.

We aim to acknowledge reports within **72 hours** and release coordinated patches promptly.
