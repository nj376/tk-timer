# Time Keeper Help

Time Keeper tracks the time spent on each client folder, tied to its Git repo: timer, jobs, counters, monthly plan and Markdown and Excel export. Everything is stored in the client repo (`.timekeeper/`, `timesheets/`); the tool never commits or pushes.

A **job** is best written `Project : activity`. During a day you can switch from one job to another and back: times add up.

## Set up a repo

In the client repo:

```sh
tk init                     # questions in a terminal
tk init --name ACME --start-date 2026-09-01 --days 7.5 --hours 7 --hooks   # no questions
```

Or in the app: **File › Set up a repo...** Both give the same result:

```
.timekeeper/config.json      settings (commit it)
.timekeeper/timelog.jsonl    event log (commit it)
timesheets/                  monthly exports (commit them)
.claude/settings.json        Claude Code hooks (commit it)
.gitignore                   + .timekeeper/heartbeat and .timekeeper/timelog.lock
```

- **Plan days**: in quarters only (7, 7.25, 7.5, 7.75…). `0` = no plan: everything works, without gauge or alert.
- **Hours per day**: whole number from 1 to 24.
- The first month is pro rata of the working days left from the start date.

Changing the plan later adds a period without touching past months:

```sh
tk config --days 10                    # from the current month
tk config --days 10 --from 2027-01     # from a chosen month
```

Never track a repo: `tk ignore` (creates `.timekeeper-ignore`, valid on every Mac). To undo: `tk unignore`.

## Daily use (CLI)

```sh
tk start "Project : activity"  # start (no argument: resume the last job)
tk pause                       # pause / resume
tk new-job "Project : other"   # close the segment and restart on a new job
tk comment "Mockup approved"   # comment on the current job
tk stop
tk status                      # status, counters, plan
tk export [YYYY-MM]            # write timesheets/YYYY-MM.md and .xlsx (current month)
```

Example of `tk status`:

```
Client        ACME
Status        ● running since 10:48
Job           Website : workflow design
Segment       1h12
Today         5h42
This month    40h24 / 52h30 (76%)  alert at 42h00
Since 01/09   121h22
Hooks         active, last activity 11:56
```

### Fixing

```sh
tk log [--day 2026-11-26]                                 # segments of the day, with their start time
tk edit 09:00 --start 08:30 --end 10:00 [--job "…"]       # fix the 09:00 segment
tk edit 09:00 --delete                                    # delete it
tk edit --add --start 14:00 --end 15:15 --job "…"         # add a forgotten segment
tk stop --at 18:00                                        # settle a timer left running
```

`--day` defaults to today. A segment overlapping another is flagged ("⚠ Overlaps…") but saved. The log is never rewritten: a fix is a new event.

Exit codes: 0 = success, 1 = error, 2 = missing or invalid input. Outside a terminal (Claude Code), no question is asked: everything goes through options.

## Monthly export

`tk export` (or EXPORT in the app) writes two files. The app also writes them on its own when its window is closed or when it quits.

**`timesheets/YYYY-MM.md`**, the work log: day by day, time per job, comments, then a plan summary. Under each worked day are also **the day's Git commits** (yours, from `git config user.email`), without merges or commits that only touch `.timekeeper/` and `timesheets/`, and the Claude Code session summaries. Claude Code tokens are there too: per day and per project, and in the summary, the month's total per project with the running total since the start.

**`timesheets/YYYY-MM.xlsx`**, the timesheet to archive or hand to the client, without commits or session summaries:

- **Summary** sheet (first, A4 portrait): client information, month overview (hours planned, worked, days worked, gap and plan usage), breakdown by project and job with each one's share;
- **Details** sheet (A4 landscape): a band per worked day with its total, then one row per job (project, activity, duration, comments), month total at the bottom.

Without a plan, the "planned", "gap" and "usage" rows are left out. A job without ":" is filed under "General". All sums are formulas: fixing a duration by hand updates the totals. Durations are real Excel durations (shown `5h42`), with their equivalent in decimal hours and days. The file is regenerated on each export: hand-made formatting would be overwritten, work on a copy.

## Claude Code hooks

```sh
tk install-hooks       # adds the hooks to .claude/settings.json, leaving the others alone
tk uninstall-hooks     # removes only the time keeper's
```

What they do:

- **Session start**: a notification if the timer is stopped or left running.
- **Each message and each Claude action**: heartbeat (activity). A long task run by Claude counts as time spent.
- **30 min without activity** (adjustable): the timer is stopped at the time of the last activity, with a "Timer stopped at 18h12" notification. This auto stop only applies to segments where Claude was active: a timer started by hand for work outside Claude Code is never stopped.
- **Session end**: STOP if the timer is running, and an automatic comment under the current job summing up the session: "Claude Code session: 23 messages, 14 files changed (export.py, cli.py, gui.py, +11)". Only the number of messages and the repo files changed are kept, never the text of the messages.
- **Tokens**: during the session (at most every 5 minutes, to keep the log small) and at its end, the tokens used by Claude (subagents included) are read from Claude Code's session log and recorded per day and per job. A very long session, or one never closed, is thus counted as it goes. Each reply is attached to the job running at that moment. Input counts everything Claude read, cache included; output, everything it wrote. A resumed session is never counted twice.
- **Plan**: alert at 80% then 100%, only once a month (even across Macs).

The hooks never write anything to the conversation (zero tokens), always exit with code 0 and do nothing if `tk` is not installed on the Mac or the repo is not set up.

The heartbeat can be turned off in the settings (`tk config --heartbeat off`).

### Allowing notifications

Notifications go through `osascript`: macOS attributes them to **Script Editor**. The first time, macOS may ask for permission. If no notification shows up:

1. run once in a terminal `osascript -e 'display notification "test" with title "Time Keeper"'`;
2. check **System Settings › Notifications › Script Editor**: notifications allowed.

## App

```sh
tk gui                 # opens the app on the current repo (separate process, returns at once)
```

Or `/Applications/Time Keeper.app`, which reopens the last repo used.

- One window per repo; **File › Open a repo...** (⌘O) opens another. **Recent repos** in the same menu.
- START / PAUSE / RESUME, STOP, NEW JOB (completion on jobs already used), comment (Enter to add), EXPORT (.md and .xlsx).
- ⌃ icon: minimal mode (thin bar). ⬆ icon: update. ⚙ icon: settings.
- Under each counter (today, this month, since the start): Claude Code tokens, in / out, once a session has recorded some. Also in `tk status`.
- Changes made by the CLI or the hooks show up within a second.

## Language

French or English, for the app, the CLI, the notifications and the export. **Language** in the settings (⚙), or the **Langue / Language** menu; in a terminal: `tk lang en` or `tk lang fr`. The choice applies to the whole Mac. Job names and comments are never translated.

## Updates

- The app checks at startup, then once a day, whether a new version is published on GitHub. If so, a banner says so.
- In a terminal: `tk version` shows the installed version and checks for a newer one.
- To update: `tk update`, or **Help › Update...** in the app (checks, then **Install the update**, then **Restart Time Keeper**).

Nothing is ever installed on its own: updates happen only when you ask.

The check queries GitHub (public repo, no account needed). Without a network, it gives up without blocking.

## About

**Time Keeper › About Time Keeper** menu: installed version, license (MIT), link to the website and **Update** button. On the command line: `tk version`.
