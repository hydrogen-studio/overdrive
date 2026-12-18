<div align="center">

# ⚡ Overdrive

**Pick a running app in your browser. Give it all of your computer.**

![Windows](https://img.shields.io/badge/Windows-supported-4cc9f0) ![Linux](https://img.shields.io/badge/Linux-supported-4cc9f0) ![macOS](https://img.shields.io/badge/macOS-supported-4cc9f0) ![Python](https://img.shields.io/badge/Python-3.8+-ffb84d) ![License](https://img.shields.io/badge/license-MIT-5be49b)

</div>

Overdrive is a tiny local server plus a browser dashboard. It lists every running app, you click one, and Overdrive gives it top priority while everything else steps aside. One click restores everything.

```
 Browser dashboard  ──HTTP + token──▶  Python backend (psutil)  ──▶  OS scheduler, power, sleep
   pick app, Boost                      127.0.0.1 only
```

## Features

| | |
|---|---|
| 🎯 **Pick any app** | Live list of running apps grouped by name, with CPU and memory, search and sort |
| 🚀 **Boost** | High CPU priority, all cores allowed, high disk I/O priority (child processes included) |
| 🔇 **Focus** | Also lowers priority of busy background apps |
| 🧊 **Max** | Can freeze background hogs (browsers and terminals are never frozen) and switches on the performance power mode |
| ☕ **Keep awake** | Blocks sleep and screen-off while boosting |
| 🧹 **Auto restore** | Everything is put back when the app closes, on Restore, or when you quit Overdrive |
| 📊 **Live monitor** | CPU graph, per-core bars, memory, battery, activity log |
| 🛡️ **Safe by design** | Binds to `127.0.0.1`, one-time token, Host check, system processes protected |

## Quick start

```bash
git clone https://github.com/hydrogen-studio/overdrive
cd overdrive
```

| OS | Run |
|---|---|
| Windows | right-click `run.bat` → **Run as administrator** |
| Linux | `sudo bash run.sh` |
| macOS | `sudo bash run.sh` |

Your browser opens at <http://localhost:8787>. Needs Python 3.8+. Dependencies install automatically into `.venv`.

Without admin/sudo, Overdrive still works but cannot raise priority above normal; it slows background apps instead.

## How it works per OS

| Feature | Windows | Linux | macOS |
|---|---|---|---|
| Priority | High priority class | nice −10 | nice −10 |
| Disk priority | `IOPRIO_HIGH` | ionice best-effort 0 | n/a |
| CPU cores | affinity: all | affinity: all | n/a |
| Power mode | `powercfg` High performance | `powerprofilesctl` performance | n/a |
| Keep awake | `SetThreadExecutionState` | `systemd-inhibit` | `caffeinate` |

## API

All calls need the `X-Token` header (the dashboard gets it automatically).

| Method | Path | Body |
|---|---|---|
| GET | `/api/state` | system stats, app list, active session, log |
| POST | `/api/boost` | `{name, pids, options:{trim,freeze,power,awake}}` |
| POST | `/api/restore` | |
| POST | `/api/kill` | `{name, pids}` |

Set `OVERDRIVE_PORT` to change the port, `OVERDRIVE_NO_BROWSER=1` to not open the browser.

## Project layout

```
backend/server.py   HTTP API and all OS logic
frontend/index.html dashboard
docs/index.html     landing page (enable GitHub Pages on /docs)
run.sh / run.bat    launchers
```

## Roadmap

Saved per-app profiles · auto-boost when a chosen app starts · GPU stats · tray icon

## Notes

Freezing and priority changes affect other programs. Save your work first. Use at your own risk. MIT licensed.
