## Summary

<!-- Briefly describe what changed and why. -->

## Area

- [ ] 3D Printed CAD (`mech3d/aircraft*.py`)
- [ ] Foamboard / Laser / Hot-Wire (`mech3d/foam*.py`, `hilo*`)
- [ ] Balsa Wood (`mech3d/balsa*.py`)
- [ ] Aerodynamics, CG & Servo Kinematics (`fuerza*`, `equilibrio*`, `radio*`)
- [ ] Flight Simulator & Multiplayer (`sim*`, `app/rooms.py`, `app/combate.py`)
- [ ] Workshop UI / i18n (EN & ES) / Mobile 4G
- [ ] Server / Deployment / CI (`app/public.py`, `deploy/`)

## Verification Checklist

- [ ] Tested locally (`./run.sh`) with zero console errors
- [ ] Verified desktop (`1366x768`) and mobile (`390x844` / `844x390` landscape) if UI changed
- [ ] Both **English** and **Español** strings updated if text changed
- [ ] Relevant automated tests pass (`test_sim_red.mjs`, `test_fuerza_ecuaciones.mjs`, `test_rooms.py`, etc.)
- [ ] `.dockerignore` allowlist updated if any new runtime file was added
- [ ] No secrets, `.env` files, or local machine paths (`/home/...`) included
