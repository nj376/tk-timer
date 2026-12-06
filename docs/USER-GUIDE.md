# Time Keeper user guide

*English · [Français](MODE-EMPLOI.md)*

*A step-by-step guide with screenshots. For every command and option in detail, see the reference help: [`HELP.md`](../timekeeper/HELP.md).*

Time Keeper measures the time you spend on each client, tied to that client's Git repo. This guide shows you how to set up a repo, track a working day, keep an eye on your monthly plan and produce the month's timesheet.

The screenshots show a fictitious client, **ACME**, on Thursday 26 November 2026.

## Contents

1. [Three words to know](#1-three-words-to-know)
2. [First launch](#2-first-launch)
3. [Setting up a client repo](#3-setting-up-a-client-repo)
4. [The main window](#4-the-main-window)
5. [A working day](#5-a-working-day)
6. [With Claude Code: automatic tracking](#6-with-claude-code-automatic-tracking)
7. [Watching the plan](#7-watching-the-plan)
8. [Minimal mode](#8-minimal-mode)
9. [Exporting the timesheet](#9-exporting-the-timesheet)
10. [Fixing a mistake](#10-fixing-a-mistake)
11. [Settings](#11-settings)
12. [Working on several Macs](#12-working-on-several-macs)
13. [Updates](#13-updates)
14. [FAQ](#14-faq)

Installation is described in the [README](../README.md#installation-once-per-mac).

---

## 1. Three words to know

- **Client repo**: one Git folder per client. Time Keeper keeps its data there (`.timekeeper/`) along with the timesheets (`timesheets/`). Once the repo is set up, the tool knows which client it is.
- **Job**: what you are working on, written `Project : activity`, for example `Website : workflow design`. A job without " : " goes into the "General" project. Within a day you can switch between jobs and come back to them: the times add up.
- **Plan**: the number of days agreed per month with the client (for example 7.5 days of 7 hours, i.e. 52h30). It is optional: without a plan, everything else works.

## 2. First launch

Open **Time Keeper** from the Applications folder (or type `tk gui` in a repo's terminal). The first time, the app asks which repo to track:

<p align="center"><img src="user-guide/bienvenue.png" width="460" alt="Welcome window"></p>

- **Open a repo...**: for a repo that is already set up (on another Mac, for example).
- **Set up a repo...**: for a new client.

After that, the app always reopens the last repo used. The others are in **File › Recent repos**.

## 3. Setting up a client repo

If you open a repo that is not tracked yet, the app offers to set it up:

<p align="center"><img src="user-guide/repo-non-suivi.png" width="408" alt="Repo not tracked yet"></p>

**Never track this repo** is for a repo that is not a client folder: the question will not be asked again, on any Mac.

**Set up** (or **File › Set up a repo...**, ⌘N) opens the form:

<p align="center"><img src="user-guide/configurer.png" width="520" alt="Repo setup form"></p>

| Field | What to enter |
|---|---|
| **Repo** | the client's folder (**Choose...** button) |
| **Client name** | the client's name, as it will appear on the timesheet |
| **Start date** | when the engagement starts; the first month is counted pro rata of the working days |
| **Plan days per month** | in quarter days (7, 7.25, 7.5…); `0` = no plan |
| **Hours per day** | the length of a day, to convert hours into days |
| **Auto stop after idle time** | after how many minutes without Claude Code activity the timer stops by itself (30 by default) |
| **Install the Claude Code hooks** | leave it checked if you work with Claude Code (see [section 6](#6-with-claude-code-automatic-tracking)) |

The green box computes the monthly plan and the alert threshold (80%). The grey box lists what will be created in the repo.

> In a terminal, `tk init` asks the same questions and gives the same result.

## 4. The main window

<p align="center"><img src="user-guide/en-cours.png" width="400" alt="Main window, timer running"></p>

From top to bottom:

1. **The timer state**: "Running" (green), "Paused" (orange) or "Stopped" (grey). On the right, three icons: **⌃** switches to [minimal mode](#8-minimal-mode), **⬆** checks for [updates](#13-updates), **⚙** opens the [settings](#11-settings).
2. **The client name**, the repo path and today's date.
3. **The current job** and the stopwatch for the current segment (since the last start, resume or job change).
4. **The buttons** START / PAUSE / RESUME, STOP and NEW JOB.
5. **Three counters**: today, this month, since the start date. Under each counter, the tokens used by Claude Code (input / output), as soon as a session has recorded some.
6. **This month's plan**: hours worked against hours planned, percentage, a gauge with a marker at 80%, and the gap (negative until the plan is reached).
7. **The "Current job description" field** to add a comment to the job (see below).
8. **At the bottom**: the state of the Claude Code hooks with the time of the last activity, and the **EXPORT** button.

The window updates by itself: whatever the `tk` command or the hooks do shows up within a second.

## 5. A working day

### Starting

In the morning, the timer is stopped. The last job used is shown:

<p align="center"><img src="user-guide/arrete.png" width="400" alt="Timer stopped"></p>

- **START** starts counting on that job.
- **NEW JOB** lets you pick another one before starting.

### Choosing or creating a job

**NEW JOB** opens this window:

<p align="center"><img src="user-guide/nouveau-job.png" width="440" alt="Choosing a job"></p>

Type `Project : activity`, or click a job you have already used (double-click to confirm straight away). Typing suggests existing jobs from the first letters: always using the same label keeps the totals clean.

If the timer is running, **NEW JOB** closes the current segment and immediately starts again on the new job: no need to STOP then START.

### Taking a break

**PAUSE** suspends counting, **RESUME** restarts it on the same job:

<p align="center"><img src="user-guide/pause.png" width="400" alt="Timer paused"></p>

The stopwatch starts again from zero at each resume: it shows the current segment. The counters add everything up.

### Adding a comment

Type a note in **Current job description** then press **Enter**: it is attached to the current job (for example "Mockup approved by the client"). Comments appear in the timesheet, under that day's job.

### Stopping

**STOP** at the end of the day. If you forget, no harm done:

- with Claude Code, the timer stops by itself after 30 minutes without activity, at the time of the last activity;
- a timer left running until the next day is flagged when the app opens: you choose the end time.

### From the terminal

Everything can also be done with the `tk` command, in the client's repo (or by asking Claude Code):

```sh
tk start "Website : workflow design"    # start (no argument: resumes the last job)
tk pause                                # pause, then resume
tk new-job "Handbook : review"          # switch job
tk comment "Mockup approved"            # comment on the current job
tk stop                                 # stop
tk status                               # where things stand
```

## 6. With Claude Code: automatic tracking

If the hooks are installed (box checked at setup), Claude Code keeps the timer up to date without you thinking about it:

- **when a session opens**, a macOS notification warns you if the timer is stopped;
- **every message and every action by Claude** counts as activity, even during a long task Claude carries out on its own;
- **after 30 minutes without activity**, the timer stops at the time of the last activity, with a "Timer stopped at 18h12" notification: no ghost time is counted;
- **at the end of the session**, the timer is stopped and a summary is added under the job ("Claude Code session: 23 messages, 14 files changed"); the text of the messages is never kept;
- **the tokens** used are recorded as you go, per day and per job.

The hooks never write anything into the conversation: they cost no tokens. At the bottom of the window, "∿ Hooks active · activity 2 min ago" confirms they are working.

A timer started by hand for work outside Claude Code (a meeting, a call) is never stopped automatically.

> No notification? macOS attributes them to **Script Editor**: check **System Settings › Notifications › Script Editor**. Details in [`HELP.md`](../timekeeper/HELP.md#allowing-notifications).

## 7. Watching the plan

The gauge fills up during the month. The orange marker shows 80%. Once past that threshold, a banner says so, with the time left:

<p align="center"><img src="user-guide/alerte-forfait.png" width="400" alt="80% plan alert"></p>

A macOS notification is sent at 80%, then at 100%, only once per month (even if you work on several Macs). Beyond 100%, the gauge turns orange and the banner shows the overrun.

To change the plan (renegotiation, new contract), use the [settings](#11-settings): the new plan applies from the current month, past months do not change.

## 8. Minimal mode

The **⌃** icon shrinks the window to a thin bar, to keep in a corner of the screen:

<p align="center"><img src="user-guide/mode-minimal.png" width="420" alt="Minimal mode"></p>

It shows the state (coloured dot), the job, the stopwatch, a pause / resume button and **⌄** to go back to the full window. The app remembers this for each repo.

## 9. Exporting the timesheet

**EXPORT** writes (or rewrites) the current month's timesheet into the repo's `timesheets/` folder. A banner confirms the export; **✕** closes it:

<p align="center"><img src="user-guide/export.png" width="400" alt="Monthly export"></p>

The export also happens by itself when you close the window or quit the app. In a terminal: `tk export` (current month) or `tk export 2026-10` (a past month).

Two files are produced.

### `YYYY-MM.xlsx`: the timesheet to send to the client

The **Summary** sheet (A4 portrait): the client information, the month overview (planned, worked, gap, plan usage) and the breakdown by project and job:

<p align="center"><img src="user-guide/excel-recapitulatif.png" width="640" alt="Timesheet: Summary sheet"></p>

The **Details** sheet (A4 landscape): one band per day worked with its total, then one line per job, with the comments:

<p align="center"><img src="user-guide/excel-detail.png" width="800" alt="Timesheet: Details sheet"></p>

All totals are formulas: if you fix a duration by hand in Excel, the totals follow. Careful: the file is **rewritten on every export**. To touch it up, work on a copy.

Decimal numbers follow your Mac's regional settings (`52,50` or `52.50`).

### `YYYY-MM.md`: the work log

For you: day by day, the time per job, the comments, **the day's Git commits**, the Claude Code session summaries and the tokens, then the plan summary:

```markdown
### Thursday 26 November 2026 | Day total 5h00
- Website : workflow design = 2h00
  - Mockup approved by the client
  - Claude Code session: 18 messages, 6 files changed (workflow.py, sources.yml, README.md, +3)
- Procedures handbook : current state review = 3h00

*Commits:*
- `a1b2c3d` Monitoring workflow: source collection
```

## 10. Fixing a mistake

Fixes are made in the terminal, in the client's repo. First list the day's segments, with their start time:

```sh
tk log                       # today
tk log --day 2026-11-24      # another day
```

Then fix a segment by its start time:

```sh
tk edit 09:00 --start 08:30 --end 10:00             # change the times
tk edit 09:00 --job "Website : mockup"              # change the job
tk edit 09:00 --delete                              # delete the segment
tk edit --add --start 14:00 --end 15:15 --job "Client call"   # add a forgotten one
tk stop --at 18:00                                  # stop a forgotten timer, at 18:00
```

Nothing is ever erased: each fix is added to the log, and all totals are recomputed. Remember to **EXPORT** again if the month's timesheet has already been sent.

## 11. Settings

The **⚙** icon opens the repo settings:

<p align="center"><img src="user-guide/parametres.png" width="408" alt="Repo settings"></p>

- **Client**: client name and start date.
- **Monthly plan**: days (in quarters) and hours per day. A change applies from the current month.
- **Claude Code**: install or remove the hooks for this repo, turn on the heartbeat (which enables the auto stop) and set the idle delay.
- **Language**: English or French, for the app, the `tk` command, notifications and exports. The choice applies to the whole Mac.
- **Tracking**: **Stop tracking this repo** sets it aside (reversible with **File › Track a repo again...**).

**Save** to confirm, **Cancel** to go back without changing anything.

## 12. Working on several Macs

The data travels with the client's repo, through Git:

1. when you arrive on a Mac: `git pull`;
2. when you leave: `git commit` then `git push` (Time Keeper never commits or pushes for you).

A timer left running on another Mac is flagged ("timer left running on MacBook"): you choose the end time.

## 13. Updates

Nothing installs by itself. The app checks at startup and then once a day, and shows a banner when a new version exists.

The **⬆** icon (or **Help › Update...**) opens the **About** window:

<p align="center"><img src="user-guide/a-propos.png" width="460" alt="About and update"></p>

The button changes with each step: **Update** checks, **Install the update** installs, **Restart Time Keeper** finishes. In a terminal: `tk update`.

## 14. FAQ

**I forgot to stop the timer last night.**
When it opens, the app offers to close it: the suggested time is the last known activity, and you can change it. In a terminal: `tk stop --at 18:00`.

**I worked without starting the timer.**
Add the segment afterwards: `tk edit --add --start 14:00 --end 15:15 --job "…"` (with `--day 2026-11-24` for another day).

**I clicked EXPORT but I can't find the file.**
It is in the `timesheets/` folder **of the repo open in the window**: the path is shown under the client name. If it is not the right repo, open the right one from **File › Recent repos**.

**I formatted the Excel sheet and the export wiped it out.**
The file is rewritten on every export (and when the app quits). Always work on a copy.

**Can I track several clients at once?**
Yes: one window per repo (**File › Open a repo...**, ⌘O). Each repo has its own timer and its own plan.

**Where is the full help?**
In the app: **Help › Time Keeper Help** (⌘?). In a terminal: `tk guide`. Online: [`HELP.md`](../timekeeper/HELP.md).
