# Security Policy — UrbanNexaAI

## 1. Reporting a Vulnerability

If you discover a security vulnerability in **UrbanNexaAI**, please **do not** open a public GitHub Issue or Pull Request.

- **Private Disclosure:** Create a private **GitHub Security Advisory** at `https://github.com/NguyenTriBaoThang/UrbanNexaAI/security/advisories`, or contact the repository maintainer (`@NguyenTriBaoThang`) directly.
- **Include in Report:** Affected component/route, reproduction steps or PoC, impact assessment, and any suggested remediation.

---

## 2. Security Controls & Secret Hygiene

| Control | Standard / Implementation |
|---|---|
| **Passwords** | Argon2id (`argon2-cffi`) with automatic legacy hash upgrade |
| **Tokens & Sessions** | RS256 JWT (`900s` TTL) + HTTP-only `SameSite=Lax` rotating refresh cookies with replay detection |
| **Admin MFA** | RFC 6238 TOTP mandatory for `admin` in `production` (`ADMIN_MFA_REQUIRED`) |
| **Authorization** | Deny-by-default RBAC (`app/api/permissions.py`, [docs/RBAC_MATRIX.md](./docs/RBAC_MATRIX.md)) + ownership guards |
| **Secrets Encryption** | Integration credentials encrypted at rest using Fernet (`INTEGRATION_SECRETS_KEY`) |
| **HTTP Hardening** | `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`, CSRF `Origin` check, HSTS in production |
| **Secret Scanning** | `python scripts/secret_scan.py` checks Git-tracked files for credentials and unignored `.env`/`.sqlite*`/`.key` files |

---

## 3. Data & Payment Safety Rules

1. **No Secrets in Git:** `.env`, `.env.*` (except `*.example`), `.local-secrets/`, `*.sqlite*`, `*.key`, and `*.pem` are strictly excluded via `.gitignore` and verified by `scripts/secret_scan.py`.
2. **Payment Gateways:** VNPay/MoMo stay locked to `sandbox` unless `PAYMENT_LIVE_APPROVED=true`, valid merchant credentials, public HTTPS Return/IPN URLs, and [M0-27 deployment sign-off](./docs/baselines/M0-27-deployment-security-checklist.md) are completed.
3. **Dependency & Deployment Scanning:** Automated secret, config, Python (`pip-audit`), and Node (`npm audit`) checks run via [.github/workflows/security.yml](./.github/workflows/security.yml). Dependabot pull requests and automatic merging are disabled.
4. **Dataset Licensing:** `data/raw/hcmc_flood_reports_2002_2026.csv` (`CC BY-NC 4.0`) is restricted to non-commercial research ([NOTICE](./NOTICE)).
