# Security Policy / Política de Seguridad

## Supported Versions

Only the latest `main` branch deployed to [rcplaneworkshop.com](https://rcplaneworkshop.com) receives security updates.

| Version | Supported |
| ------- | --------- |
| `main`  | Yes       |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities (such as remote code execution, XSS, WebSocket relay abuse, denial of service, or path traversal).

Instead, use **GitHub Private Vulnerability Reporting** on this repository (`Security` tab -> `Report a vulnerability`), including:
1. Affected endpoint, module, or file (`app/public.py`, `app/rooms.py`, `app/shared.py`, frontend modules, etc.).
2. Minimal reproduction steps or payload.
3. Expected impact.

We aim to acknowledge reports within **72 hours** and ship a verified fix as quickly as possible.

## Security Design Principles

- **Zero PII / Zero IP disclosure in multiplayer**: `/api/fly` uses a server WebSocket relay (`app/rooms.py`) — never peer-to-peer WebRTC — and never logs or persists visitor IP addresses, player names, or aircraft payloads.
- **Sandboxed CAD workers**: Heavy OpenCASCADE (`build123d`) builds run in isolated fork workers (`app/public_worker.py`) with strict wall-clock, memory, and per-IP concurrency caps.
- **Strict Content Security Policy**: HTML entrypoints enforce hash-locked `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `Cross-Origin-Opener-Policy: same-origin`, and strict input validation.
