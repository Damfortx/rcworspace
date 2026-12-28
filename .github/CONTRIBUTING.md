# Contributing to RC Plane Workshop

Thanks for your interest in improving **RC Plane Workshop**!

## Branch & Merge Rules

- `main` is a **protected branch**: direct pushes and force-pushes are disabled.
- All changes must arrive via a **Pull Request** from a feature branch or fork.
- Every Pull Request requires:
  1. Passing automated CI checks (`CI / verify`).
  2. Explicit Code Owner approval (`@Damfortx`).
  3. All review conversations resolved before merging.

## Local Setup

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r deploy/requirements.txt -r deploy/requirements-web.txt

# Run the public server locally (landing page + /workshop + multiplayer rooms)
./run.sh

# Or run the auto-reloading FastAPI dev server
./run.sh dev
```

Open `http://127.0.0.1:8000`.

## Running Tests

```bash
# Node.js simulator network protocol, aerodynamics & equations tests
node docs/avion/tests/test_sim_red.mjs
node docs/avion/tests/test_fuerza_ecuaciones.mjs

# Python multiplayer WebSocket relay & stats tests
.venv/bin/python docs/avion/tests/test_rooms.py
.venv/bin/python docs/avion/tests/test_stats.py
```

## Coding & Privacy Guidelines

1. **No build step required in local dev**: Frontend files under `app/static/plane/` are native ES modules (`three` via `importmap`). Production bundling (`deploy/empaqueta.py`) happens only at release time.
2. **Allowlist discipline**: `.dockerignore` is an explicit allowlist (`!path`). If you add a new Python module in `app/` or `mech3d/`, add it to `.dockerignore` — `deploy/check.py` and CI enforce this automatically.
3. **Clean room licensing**: Never copy code or data from non-commercial or copyleft flight simulators (e.g., PicaSim or CRRCSim). Cite published aerodynamic textbooks/NACA reports for equations and coefficients.
4. **No personal paths or secrets**: Never commit `.env` files, API keys, or machine-specific paths (`/home/...`, `C:\Users\...`). CI scans every PR and rejects violations.
5. **Bilingual UI (EN + ES)**: Keep UI strings concise, honest (beta tone for unflown calculations), and functional across mobile (`390x844`, `844x390` landscape) and desktop (`1366x768`, `1920x1080`).
