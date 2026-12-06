# Time Keeper

*English · [Français](README.fr.md)*

Time Keeper answers three questions for each client folder: **how much time I spend on it, on what exactly, and where I stand against my monthly plan.**

It is built for one way of working: **one GitHub repo per client**, with work done almost always **through Claude Code**. Time tracking is tied to the repo: once the repo is set up, the tool knows which client it is, there is nothing else to specify.

<p align="center"><img src="docs/user-guide/en-cours.png" width="360" alt="Time Keeper main window"></p>

**🌐 [Website](https://nj376.github.io/tk-timer/)** · **📖 [Illustrated user guide](docs/USER-GUIDE.md)**: set up a repo, track a working day, watch the plan, export the timesheet.

## What it does

**Track time per job.** A *job* is what you are working on, written `Project : activity` (for example `Monitoring system : workflow design`). You start, pause, switch job, stop; you can come back to a job several times a day, times add up. Comments can be added to the current job ("mockup approved by the client").

**Count without thinking about it, thanks to Claude Code.** The two classic slips are forgetting to start the timer and forgetting to stop it. Claude Code *hooks* take care of both:
- when a session opens, a macOS notification reminds you the timer is stopped;
- each message and each Claude action counts as activity, including a long task Claude runs on its own;
- after 30 minutes without activity, the timer stops by itself **at the time of the last activity**: no phantom time is counted;
- the tokens Claude uses are recorded as you go (every 5 minutes at most), per day and per project;
- when the session closes, the timer is stopped cleanly.

These hooks never write anything to the conversation: they cost **zero tokens**.

**Follow the monthly plan.** If the client has a plan (for example 7.5 days of 7 hours, i.e. 52h30 a month), a gauge shows the month's usage and the gap to the plan, and raises an alert at 80% then 100%. The first month is pro rata of working days. Without a plan, everything else works.

**Produce the timesheet.** Each month, an Excel workbook to archive or send to the client (`timesheets/2026-11.xlsx`: a Summary sheet with the month overview, the plan and the breakdown by project and job, and a Details sheet day by day; print-ready A4), and a Markdown work log (`timesheets/2026-11.md`), day by day and job by job, with comments, **the day's Git commits** and a summary. Each Claude Code session also leaves an automatic summary (number of messages, files changed), never the text of the messages:

```markdown
### Thursday 26 November 2026 | Day total 5h00
- Website : workflow design = 2h00
  - Mockup approved by the client
  - Claude Code session: 18 messages, 6 files changed (workflow.py, sources.yml, README.md, +3)
- Procedures : review of the existing = 3h00

*Commits:*
- `a1b2c3d` Monitoring workflow: source collection
- `e4f5a6b` Monitoring workflow: keyword filtering

## Summary for November 2026
- Hours planned: 52h30
- Hours worked: 60h00
- Gap to plan: +7h30
```

**Three ways to use it**, sharing the same data:
- **the macOS app**: a small window per repo, with the timer, counters (today, this month, since the start), the plan gauge and a minimal mode as a thin bar;
- **the `tk` command** in a terminal, or straight from Claude Code (`tk start`, `tk status`, `tk export`…);
- **the Claude Code hooks**, working in the background.

## How it works

- **Data lives in the client repo**, in `.timekeeper/`: an append-only event log (`timelog.jsonl`: a line is never changed, a fix is a new event) and the settings (`config.json`). All figures are computed from this log.
- **Several Macs**: data travels with the repo through Git, nothing else to sync. The tool never commits or pushes.
- **Several clients at once**: each repo is independent, with its own window.
- **Bilingual**: English or French (app settings, `tk lang en|fr`), for the app, the CLI, the notifications and the export.
- **Lightweight**: the `tk` command and the hooks use only the Python standard library; only the app adds PySide6, as an option.

## Installation (once per Mac)

Requirements: macOS, Python 3.11 or newer and [pipx](https://pipx.pypa.io).

```sh
brew install pipx && pipx ensurepath     # if pipx is not installed yet (Intel Mac: see below)
```

With the desktop app:

```sh
pipx install 'timekeeper[gui] @ git+https://github.com/nj376/tk-timer.git'
tk install-app        # creates /Applications/Time Keeper.app
```

Without the app (for example a headless Mac): CLI and hooks only, without PySide6.

```sh
pipx install git+https://github.com/nj376/tk-timer.git
```

### Updating

On each Mac:

```sh
tk update        # checks, and installs only if there is a newer version
```

Or **Help › Update...** in the app. Nothing is ever installed automatically; the app only shows a banner when a new version exists.

Run `tk install-app` again only if the app no longer starts (pipx's Python version changed).

### Several Macs

Data travels with the client repo: `git pull` when you arrive, `git commit` + `git push` when you leave. Nothing else to sync. `heartbeat` and `timelog.lock` belong to each Mac (ignored by Git).

A timer left running on another Mac is flagged ("timer left running on MacBook"): you choose the end time.

### Intel Mac

Homebrew no longer supports Intel Macs (since September 2026): its Python can no longer install pipx. Use the official Python from python.org instead:

1. `xcode-select --install` if Git is not installed yet.
2. Install **Python 3.13** from [python.org](https://www.python.org/downloads/macos/) ("macOS 64-bit universal2 installer").
3. Install pipx with that Python, calling it by its full path (`python` may point to another Python, Anaconda for example):

   ```sh
   /usr/local/bin/python3.13 -m pip install --user pipx
   /usr/local/bin/python3.13 -m pipx ensurepath
   ```

4. Close and reopen the Terminal, then run the installation commands above (`pipx install …`, `tk install-app`).

Updates then work as on any other Mac (`tk update` or the ⬆ icon).

## Usage

To get started, follow the **[illustrated user guide](docs/USER-GUIDE.md)**, step by step with screenshots (French: [`MODE-EMPLOI.md`](docs/MODE-EMPLOI.md)).

The reference guide (repo setup, CLI, fixes, hooks, notifications, app) is in [`timekeeper/HELP.md`](timekeeper/HELP.md) (French: [`AIDE.md`](timekeeper/AIDE.md)). It is also available:

- in the app: **Help › Time Keeper Help** (⌘?);
- in a terminal: `tk guide`.

Installed version and update check: `tk version`, or **Time Keeper › About Time Keeper** in the app.

## Development

```sh
python3 -m venv .venv
.venv/bin/pip install -e '.[gui,dev]'
.venv/bin/pytest -q
```

Tests also run on GitHub on each push (Linux without the app, macOS with it). The full procedure, with the manual checklist to run before each new version, is in [`docs/RECETTE.md`](docs/RECETTE.md) (French).

Source strings are written in French and go through `tr()` (`timekeeper/i18n.py`), which holds the English translations; a test checks every string has one.

Modules:

| File | Role |
|---|---|
| `timekeeper/engine.py` | pure computing engine: segments, rounding, counters, plan |
| `timekeeper/store.py` | client repo files, lock, config validation |
| `timekeeper/export.py` | monthly Markdown and Excel export |
| `timekeeper/hooks.py` | hooks, heartbeat, auto stop, alerts, hook installation |
| `timekeeper/xlsx.py` | minimal .xlsx writer (standard library) |
| `timekeeper/i18n.py` | FR / EN translation, language preference |
| `timekeeper/cli.py` | `tk` command |
| `timekeeper/gui.py` | PySide6 app (`gui` extra) |
| `docs/mode-emploi/`, `docs/user-guide/` | screenshots for the [French](docs/MODE-EMPLOI.md) and [English](docs/USER-GUIDE.md) user guides; `docs/mode-emploi/build.py [en]` regenerates them (sample data, Excel for the timesheet) |
| `docs/index.html`, `docs/fr/`, `docs/assets/` | [website](https://nj376.github.io/tk-timer/) (GitHub Pages, served from `docs/`) |
| `docs/icon/` | icon (SVG source); `build.py` regenerates `timekeeper/icon.icns` and `icon.png` |

## License

[MIT](LICENSE).
