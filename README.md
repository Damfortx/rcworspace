# RC Plane Workshop

[![CI](https://github.com/Damfortx/rcworspace/actions/workflows/ci.yml/badge.svg)](https://github.com/Damfortx/rcworspace/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Live Site](https://img.shields.io/badge/Live-rcplaneworkshop.com-0ea5e9)](https://rcplaneworkshop.com)

**Design, size, verify, and fly parametric RC airplanes in your browser — then build them with a 3D printer, foam board, balsa wood, or a CNC hot-wire cutter.**

Live web app: **[rcplaneworkshop.com](https://rcplaneworkshop.com)** (English & Español)

> **Beta notice:** Models, aerodynamic estimates, structural sizing, and simulator flight dynamics are calculated from first-principles geometry and classical low-speed aerodynamics, and are actively being refined with real-world build & flight feedback.

---

## Screenshots

| Desktop Workshop (3D / LW-PLA / Simple & Advanced) | Mobile Workshop & Landscape Simulator |
| :---: | :---: |
| ![Desktop Workshop](docs/assets/workshop-desktop.png) | ![Mobile Workshop](docs/assets/workshop-mobile.png) |

| Foamboard Plans, Folding & Laser Nesting | Balsa Wood Ribs, Spars & Interlocking Kits |
| :---: | :---: |
| ![Foamboard Plans](docs/assets/foamboard-plans.png) | ![Balsa Structure](docs/assets/balsa-structure.png) |

---

## What It Does

### 1. 38 Parametric Aircraft Families
Trainers, high/low-wing sport planes, STOL bush planes, gliders & motogliders, aerobatic 3D planes, biplanes, triplanes, warbirds (including inverted gull wings), twin-props, twin-booms, twin-fuselage planes, flying wings, deltas, canards, pusher jets/EDFs, seaplanes, and amphibians — from micro park-flyers to >1.5 m wingspans.

### 2. Four Build Methods from One Design
- **3D Printing (LW-PLA / PLA / PETG / ABS):** Watertight OpenCASCADE (`build123d`) solids automatically split to fit your printer bed (e.g., 220×220 mm), oriented for printing, with internal ribs/spars, alignment pins/tongues, battery hatch, motor firewall, and lying-flat or upright servo pockets (`.stl` / `.3mf` ZIP).
- **Foam Board (5 mm / 3/16″ Adams Readiboard):** Multi-page A4/Letter tiled PDF templates, step-by-step illustrated assembly guides, 3D score-and-fold preview (`foldlab`), ruler-only no-printer coordinate tracing (`tracelab`), profiled foam wing jigs, and laser-cutter SVG/DXF nesting.
- **Balsa Wood (Laser & Craft Knife, *beta*):** Interlocking ribs, fuselage formers, spar tubes/sticks, cabane struts, and fit-test pieces exported as kerf-compensated laser SVG/DXF sheets and printable 1:1 templates.
- **CNC Hot-Wire Foam Cutting (XPS / EPS):** Clean wing & fuselage core segments exported with Wirepath-compatible Z-axis span alignment, spar tube channels, and 2D DXF root/tip profiles (`hilo`).

### 3. Aerodynamics, Center of Gravity & Electronics Sizing
- Real UIUC airfoil library (`data/airfoils/`) + NACA 4-digit generator.
- Horseshoe vortex-lattice wing/tail interaction (Katz & Plotkin, *Low-Speed Aerodynamics*), slender-body pitching moment (Munk, NACA Report 184), crossflow drag (Allen & Perkins, NACA Report 1048), neutral point, static margin, stall speed, wing loading, and full interactive equation breakdown (`fuerza_ecuaciones.js`).
- Component-by-component 3D mass & inertia balance (airframe + motor + propeller + ESC + LiPo battery + servos + pushrods) and real four-bar servo linkage geometry (`radio_links.py` / `linkgeo.js`).
- **Import & Convert:** Import external `.stl` / `.obj` / `.glb` aircraft meshes or adapt a design around electronics you already own (`Con lo que tengo`).

### 4. Built-in Flight Simulator & Link-Based Multiplayer
- **6-DOF WebGL Flight Simulator (`sim_*.js`):** Runs directly from the exact geometry, mass distribution, airfoils, control-surface throws, and motor/propeller curves of your aircraft. Switch materials (foamboard, balsa, LW-PLA, PLA, PETG, ABS), propellers, motors, batteries, or CG live mid-flight.
- **Controls:** USB RC transmitters via Web Gamepad API (tested with EdgeTX / Radiomaster TX16S), dual on-screen touch sticks (Mode 1 & Mode 2, fullscreen landscape on phones), and keyboard/mouse.
- **Multiplayer Rooms & FPV Dogfight (`/workshop#sala=CODE`):** Instant link-shared rooms up to 8 pilots with zero accounts, 15 Hz 40-byte binary WebSocket state relay (`/api/fly` — no WebRTC, zero IP leakage between players), off-thread worker mesh building for other players' custom designs, FPV cockpit camera, and optional streamer/dogfight mode (`combate.py`).

---

## Architecture

```mermaid
flowchart LR
  Browser["Browser (Three.js ES Modules)\n3D Editor · Plans · 6-DOF Simulator"]
  Public["app/public.py\nFastAPI · CSP · Rate Limits · Cache"]
  Rooms["app/rooms.py + combate.py\n/api/fly 40-byte Binary WS Relay"]
  Mother["app/public_worker.py\nOn-Demand Fork Worker Pool"]
  CAD["mech3d/\nbuild123d (OpenCASCADE) · Foam · Balsa · Radio"]

  Browser <-->|"HTTPS / /a/<hash>.js / /r/<hash>.br"| Public
  Browser <-->|"WSS /api/fly (15 Hz)"| Rooms
  Public -->|"Queue + Memory/Time Caps"| Mother
  Mother --> CAD
```

### Repository Layout

```text
.
├── app/
│   ├── public.py            # Production server: CSP, queues, rate limits, asset hashes, /healthz
│   ├── public_worker.py     # Lazy-spawned fork worker pool isolating OpenCASCADE CAD builds
│   ├── server.py            # Lightweight local development FastAPI server
│   ├── rooms.py             # Multiplayer flight room WebSocket relay (/api/fly, max 8/room)
│   ├── combate.py           # Server-authoritative multiplayer FPV dogfight hit detection
│   ├── paquete.py           # Content-hashed JS/CSS chunk loader for 4G mobile fast-boot
│   ├── shared.py            # Shareable design links & strict schema normalization
│   ├── community.py         # Anonymous feedback endpoint
│   ├── stats.py             # Privacy-preserving aggregate daily counters (no IPs/UAs stored)
│   ├── *_api.py             # FastAPI routers: 3D CAD, foamboard, balsa, laser, radio, PicaSim
│   └── static/plane/        # Zero-build ES module frontend (workshop, labs, 6-DOF simulator)
├── mech3d/
│   ├── aircraft*.py         # Parametric 3D B-rep fuselage, wings, tails, amphibians, 3MF/STL
│   ├── foam*.py             # Foamboard unfolding, score-and-fold, tiled PDFs, assembly guides
│   ├── balsa*.py            # Balsa rib/former structures, laser kerf SVG/DXF & knife templates
│   ├── radio*.py / servo*   # 3D servo pockets, horns, pushrod kinematics & conflict checks
│   ├── picasim*.py          # Export package generator for PicaSim 1.9 XML
│   └── i18n.py              # Bilingual EN/ES technical drawings & BOM translations
├── data/airfoils/           # UIUC airfoil coordinate library (.dat)
├── deploy/                  # Hardened multi-stage Dockerfile, pinned hashed requirements, bundler
└── docs/avion/
    ├── home/                # Bilingual static landing & help page generators
    ├── specs/               # Engineering, aerodynamic & protocol specifications
    └── tests/               # Python, Node.js & headless Chromium CDP test suites
```

---

## Quick Start (Local Development)

### Prerequisites
- **Python 3.11+** (recommended: 3.11 on Linux/macOS/WSL2 for binary `build123d` / OpenCASCADE wheels)
- **Node.js 20+** (only needed for running `.mjs` unit tests or rebuilding landing pages)

### 1. Install Python dependencies

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r deploy/requirements.txt -r deploy/requirements-web.txt
```

### 2. Start the server

```bash
# Production-identical local server (landing page at /, workshop at /workshop, multiplayer rooms)
./run.sh

# Or auto-reloading FastAPI development server
./run.sh dev
```

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** (or **[http://127.0.0.1:8000/workshop#sim](http://127.0.0.1:8000/workshop#sim)** to jump straight into the flight simulator).

---

## Docker Deployment

The production image uses a strict `.dockerignore` allowlist, hash-pinned wheels (`--require-hashes`), non-root user `10001`, read-only root filesystem compatibility, and automatic cgroup v2 CPU/RAM worker sizing.

```bash
docker build -f deploy/Dockerfile -t rc-plane-workshop .
docker run --rm -p 8080:8080 \
  --read-only --tmpfs /tmp:size=600m,mode=1777 --tmpfs /data:size=100m,mode=1777 \
  rc-plane-workshop
```

Then visit `http://127.0.0.1:8080` (healthcheck: `http://127.0.0.1:8080/healthz`).

Optional release optimizations (documented in [`deploy/README.md`](deploy/README.md)):
- `python deploy/precompute.py` — precomputes instant `/r/<hash>.br` CAD/PDF/balsa packages for all 38 default gallery aircraft.
- `python deploy/empaqueta.py` — bundles ES modules into content-hashed `/a/<hash>.js` chunks for fast 4G mobile loading.

---

## Configuration

Copy [`.env.example`](.env.example) for local overrides. No environment variables or external databases are required to run.

| Variable | Default | Description |
| :--- | :--- | :--- |
| `HOST` / `PORT` | `127.0.0.1` / `8000` (`8080` in Docker) | Bind address and port |
| `MECH3D_HOST` | `rcplaneworkshop.com` | Public hostname for canonical URLs & WS `Origin` check |
| `MECH3D_DATA` | `/data` (or `/tmp/rcworkshop-data`) | Directory for shared design links & daily aggregate counters |
| `MECH3D_WORK` | `/tmp` | Scratch directory for isolated CAD worker subprocesses |
| `MECH3D_TRUST_PROXY` | `0` | Trust `X-Real-IP` when running behind a reverse proxy |
| `MECH3D_CAD_PROCS` | Auto (from cgroup CPU) | Subprocesses per 3D CAD build |
| `MECH3D_CAD_SLOTS` | Auto (`1`, or `2` on ≥6 CPU / 4 GB) | Concurrent 3D CAD builds |

---

## Testing

```bash
# 1. Simulator binary protocol, clock sync, quaternion interpolation & packet loss (Node.js)
node docs/avion/tests/test_sim_red.mjs

# 2. Aerodynamic wing equations & unit consistency (1,164 checks)
node docs/avion/tests/test_fuerza_ecuaciones.mjs

# 3. Multiplayer WebSocket rooms: limits, origin checks, slow readers, reconnects & bandwidth
.venv/bin/python docs/avion/tests/test_rooms.py

# 4. Privacy-preserving anonymous stats tests
.venv/bin/python docs/avion/tests/test_stats.py

# 5. Full 3D B-rep geometry, foamboard & balsa CAD suites
.venv/bin/python docs/avion/tests/test_server.py geo
.venv/bin/python docs/avion/tests/test_foam.py
```

---

## Contributing & Governance

- **`main` is protected**: All changes must go through a Pull Request, pass automated CI (`CI / verify`), and be reviewed & merged by [`@Damfortx`](https://github.com/Damfortx) (`CODEOWNERS`).
- See [CONTRIBUTING.md](.github/CONTRIBUTING.md), [SECURITY.md](.github/SECURITY.md), and [CODE_OF_CONDUCT.md](.github/CODE_OF_CONDUCT.md).

## License

Released under the [MIT License](LICENSE).
