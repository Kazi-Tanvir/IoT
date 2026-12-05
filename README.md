# Desk Station (IoT)

**Desk Station** is a voice-controlled smart study desk built on ESP32 that monitors temperature, humidity, and air quality, automates a comfort device (fan or LED strip), and can be controlled via voice (in a browser), a live web dashboard, and physical buttons.

---

## Quick Start (Mock Development)

You can test the ESP32 ↔ Backend contract without hardware using the Python mock scripts in `tools/mocks/`.

### Prerequisites
- Python 3.8+ (`pip install requests flask`)
- Node.js (for `backend/` and `dashboard/`)

### 1. Run the Mock Backend & Mock ESP32

Terminal 1 (`tools/mocks/`):
```powershell
python fake-backend.py
```

Terminal 2 (`tools/mocks/`):
```powershell
python fake-esp32.py
```

Terminal 3 (inject a test command):
```powershell
curl.exe -X POST http://localhost:3001/api/test/inject-command -H "Content-Type: application/json" -d '{\"action\":\"set_relay\",\"params\":{\"state\":true}}'
```

Verify health: `http://localhost:3001/api/health`

### 2. Run the Dashboard (Next.js)
In `dashboard/`:
```powershell
npm run dev
```
Open `http://localhost:3000`.

---

## Folder Structure

```text
IoT/
├── docs/               # Project overview, interface contracts, module guides
├── firmware/           # ESP32 Arduino / PlatformIO project
├── backend/            # Express.js REST API + Prisma ORM
├── dashboard/          # Next.js web dashboard
├── tools/
│   ├── mocks/          # fake-esp32.py & fake-backend.py
│   └── scripts/        # Helper scripts
├── hardware/           # Pin maps & wiring documentation
├── .env.example        # Root environment template
├── .gitignore
└── README.md
```

---

## Team Roles

- **Person A:** Cloud & Voice Lead (`backend/`, `dashboard/`, Vapi)
- **Person B:** Firmware Lead (`firmware/`)
- **Person C:** Hardware Lead (`hardware/`)
- **Person D:** Integration & Testing Lead (Repo, Mocks, QA)

---

## Documentation

- [Project Overview](docs/00-overview.md)
- [Interface Contracts](docs/01-interface-contracts.md)
- [Module M0 — Repo & Tooling](docs/02-module-M0-repo-tooling.md)
- [Module M4 — Backend](docs/06-module-M4-backend.md)
- [Module M5 — Dashboard](docs/07-module-M5-dashboard.md)
- [Documentation Index](docs/README.md)
