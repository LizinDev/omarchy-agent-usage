# Agent Usage

[![CI](https://github.com/LizinDev/omarchy-agent-usage/actions/workflows/ci.yml/badge.svg)](https://github.com/LizinDev/omarchy-agent-usage/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Omarchy 4](https://img.shields.io/badge/Omarchy-4.0.5-orange.svg)](https://omarchy.org/)

Agent Usage is a bar plugin for [Omarchy](https://omarchy.org/) 4 that shows
usage, plan limits and pace for your AI coding agents in one panel. It covers
Claude Code, Codex and Fireworks like the built-in panel, plus **OpenCode,
GitHub Copilot and Hermes** through collectors it bundles.

Omarchy is an Arch Linux and Hyprland desktop setup by DHH. This plugin is a
fork of its built-in **Agents** panel (`omarchy.agents`, Omarchy 4.0.5) and
replaces it in place.

![Agent Usage panel](preview.png)

[Install](#install) · [Agents](#agents-and-where-the-numbers-come-from) · [How the numbers are checked](#accuracy) · [Privacy](#privacy)

## What it adds

- **A panel built for many agents.** Every agent sits on a rail down the
  panel's edge (on the same side as the widget in the bar), ringed by its
  fullest limit, so you see every agent at once and
  nothing truncates. The page beside it opens on today's tokens in large type,
  then the limits with a pace marker and a forecast (what the current pace
  leaves at the reset, or when it runs out), the week as columns, and the
  models.
- **Three more agents.** OpenCode (the 2.x database included), the GitHub
  Copilot CLI (with your real Copilot quota as limits) and the Hermes Agent
  each get a place on the rail, with tokens by day and by model.
- **One refresh for everything.** The panel's own refresh runs Omarchy's
  collectors and the bundled ones together, so `r` in the panel, the refresh
  timer and opening the panel cover every agent. There is no systemd timer to
  install.
- **Numbers checked against an oracle.** Each bundled collector was compared
  with an independent count of the same source before it shipped (see
  [Accuracy](#accuracy) and the [devlog](DEVLOG.md)).
- **A drop-in replacement.** The manifest declares
  `omarchy.clonedFrom: "omarchy.agents"`, the convention `omarchy plugin
  clone` uses. Enabling the plugin swaps the built-in panel out of its spot in
  the bar, and anything that still calls `omarchy.agents` reaches this panel.

The record format, prepaid balances and cross-device sync are the built-in
panel's, unchanged.

## Requirements

- Omarchy 4 (tested on 4.0.5).
- `python3` 3.11 or newer (Omarchy ships it).
- For Copilot limits: the GitHub CLI `gh`, signed in (`gh auth login`).
- For OpenCode Go limits: OpenCode signed in to Go (`opencode auth login`).

## Install

```bash
omarchy plugin add https://github.com/LizinDev/omarchy-agent-usage.git --enable --yes
```

`--enable` puts the widget where the built-in Agents panel was.

From a checkout:

```bash
make install
omarchy plugin enable io.github.lizindev.agent-usage
omarchy restart shell
```

`make install` copies the plugin into
`~/.config/omarchy/plugins/io.github.lizindev.agent-usage/` (without tests,
tools and patches).

To go back to the built-in panel:

```bash
omarchy plugin remove io.github.lizindev.agent-usage
omarchy plugin enable omarchy.agents
```

## Usage

- **Bar icon:** left click opens the panel, right click launches an agent
  (`omarchy-agent --pick`), middle click shows the next agent. The tooltip
  names the agent shown and its fullest limit with the time to its reset.
- **Panel keys:** `h`/`l` switch agents, `j`/`k` scroll, `r` or Enter
  refreshes, Tab moves to the neighboring bar panel, Esc closes. You can also
  click an agent on the rail, or the tinted refresh button in the corner.
- **Rail:** each ring is the agent's fullest limit (accent on the agent shown,
  red from 90%). Hover a disc for its name, that limit and today's tokens. The
  rail sits on the same side of the panel as the widget sits in the bar.
- **Limits:** the share used, a meter whose accent tick marks how far the
  window's clock has run (fill past the tick means ahead of pace), the reset
  countdown and a forecast: `~39% left at reset`, or `Runs out in 33m` in red.
- **This week:** one column per day scaled to the busiest, today in the
  accent. Hover a column for its tokens (today adds prompts and sessions).
- **By model:** all-time, heaviest first. Hover for the input, output and
  cache split.

An agent shows up once it has recorded usage. An agent that never ran on this
machine stays off the rail, and with nothing to show the icon leaves the bar.

### IPC

| Command | Effect |
|---|---|
| `omarchy-shell agent-usage open` (or `show`) | Open the panel. |
| `omarchy-shell agent-usage close` (or `hide`) | Close the panel. |
| `omarchy-shell agent-usage toggle` | Open or close the panel. |
| `omarchy-shell agent-usage refresh` | Run every collector now. Prints `ok`. |
| `omarchy-shell agent-usage next` | Show the next agent. Prints `ok`. |
| `omarchy-shell shell toggle omarchy.agents '{}'` | The built-in panel's toggle. The shell routes it here while this plugin is enabled. |

## Agents and where the numbers come from

| Agent | Agent id | Collector | Tokens | Limits |
|---|---|---|---|---|
| Claude Code | `claude` | Omarchy's | `~/.claude/projects` transcripts | Anthropic OAuth usage (5-hour, weekly) |
| Codex | `codex` | Omarchy's | `~/.codex/sessions` rollouts | `codex app-server` RPC |
| Fireworks | `fireworks` | Omarchy's | Fireworks billing API | estimated prepaid balance |
| OpenCode | `opencode` | bundled | `opencode.db`: 2.x `session_message`/`session_v2`, 1.x `message` for sessions 2.x never migrated | OpenCode Go, when signed in |
| Copilot | `copilot` | bundled | `~/.copilot/session-state/*/events.jsonl` | `api.github.com/copilot_internal/user` with your `gh` token |
| Hermes | `hermes` | bundled | `~/.hermes/state.db` (`session_model_usage`) | none (Hermes has no quota source) |

Every collector writes one JSON **usage record** to
`~/.local/state/omarchy/agents/usage/<agent>.json`, and the panel draws
whatever lands there. [docs/usage-record.md](docs/usage-record.md) lists every
field. The bundled collectors read their sources read-only, count messages
without reading their text, and keep their last good record when a source
cannot be read.

When an Omarchy release ships its own collector for one of these agents
(upstream added OpenCode, Copilot and Hermes in October 2026), the bundled
copy steps aside and Omarchy's collector owns the record.

## Settings

The same keys as the built-in panel, in this widget's entry in
`~/.config/omarchy/shell.json`:

| Key | Default | What it does |
|---|---|---|
| `providers.<id>.enabled` | `true` | `false` hides that agent and stops its collector. `<id>` is the agent id. |
| `refreshIntervalSec` | `900` | Seconds between refreshes of every record (30 to 3600). |
| `syncMode` | `"Off"` | `"On"` writes this machine's snapshot and merges the snapshots of other machines. |
| `syncDir` | `""` | A folder synced by Syncthing, Dropbox, rsync or similar. |
| `syncFileName` | `""` (means `<hostname>.json`) | This machine's snapshot file. Use a different name on each machine. |
| `syncDeviceId` | `""` (means the hostname) | Stable device name inside the snapshot. |

Set a number with `--json` so it is stored as a number:

```bash
omarchy bar set io.github.lizindev.agent-usage refreshIntervalSec 300 --json
```

## Collectors

The panel runs the collectors itself. You only need these commands to check a
collector or debug a number.

### `bin/collect`

Runs the bundled collectors in parallel, the way Omarchy's
`omarchy-agent-usage-update` runs the packaged ones, and takes the same flags.

```
bin/collect [--force] [--limits-only] [--except <agent>]... [--json] [agent...]
bin/collect --cached [--json] [agent...]
```

| Argument | Effect |
|---|---|
| `agent...` | Run only these agent ids. Default: every bundled collector. An id may use letters, digits, `.`, `_` and `-`. |
| `--except <agent>` | Skip this agent. Repeat for more. |
| `--force`, `--limits-only` | Passed to each collector. The bundled collectors accept them and always do a full scan. |
| `--json` | Print one JSON [run receipt](docs/usage-record.md#run-receipt) on standard output. The collectors' own output goes to standard error. |
| `--cached` | Run nothing. Print the last-known records as JSON (see [Cached records](#cached-records)). Takes only agent ids and `--json`. |
| `-h`, `--help` | Print usage and exit `0`. Nothing runs. |

Each bundled collector gets 120 seconds to finish. A timeout appears as a failed
collector in the receipt. The runner skips a collector when Omarchy ships an executable with the same name in
`$OMARCHY_PATH/bin` (default `/usr/share/omarchy/bin`).

| Exit code | Meaning |
|---|---|
| `0` | Every collector that ran succeeded. |
| `1` | At least one collector failed. Its previous record is kept. With `--cached`: the record folder cannot be read, for example because the path is a file (error code `storage_unavailable`). A folder that does not exist yet is not an error. |
| `2` | Bad arguments: an unknown option, `--except` without an agent name, an invalid agent id, or `--cached` with a run option. One line on standard error. With `--json` or `--cached`, also an error object on standard output. |
| `3` | `--cached` only: a requested record is missing or invalid. The records that could be read are still printed. |

The run receipt says what happened to every bundled collector. A collector
that failed is named in `error.message`:

```console
$ bin/collect --json
{"schema": 1, "ok": false, "error": {"code": "collector_failed", "message": "Collector failed: copilot."}, "result": {"collectors": [{"id": "copilot", "status": "failed", "exit_code": 1}, {"id": "hermes", "status": "ok", "exit_code": 0}, {"id": "opencode", "status": "owned_by_native", "exit_code": null}], "unmatched": []}}
```

#### Cached records

`bin/collect --cached` reads the records in
`$XDG_STATE_HOME/omarchy/agents/usage/`, the ones Omarchy's collectors and the
bundled ones wrote. It starts no collector, makes no network request and
writes nothing. Use it to check quota before heavy work. With no agent ids it
prints every record in the folder.

```console
$ bin/collect --cached --json claude codex
{"schema": 1, "ok": false, "error": {"code": "record_unavailable", "message": "No usable record for: codex."}, "result": {"agents": [{"id": "claude", "limits": [{"label": "Session (5-hour)", "percent": 0.53, "resetsAt": "2026-12-15T03:10:00+00:00"}], "limitsFetchedAt": 1797292462433, "stale": false}], "errors": {"codex": "no record"}}}
```

[docs/usage-record.md](docs/usage-record.md#cached-records) lists every field.

### `omarchy-agent-usage-<agent>`

Each bundled collector is a standalone Python script (standard library only)
in `bin/`. Run one with `--print` to see its record without writing it:

```bash
python3 bin/omarchy-agent-usage-hermes --print
```

| Option | Effect |
|---|---|
| `--print` (alias `--stdout`) | Print the record to standard output and write nothing. |
| `--force`, `--limits-only` | Accepted for compatibility with Omarchy's runner. No effect. |
| `-h`, `--help` | Show usage. |

Exit code `0` means the record was written or printed. `1` means the source
could not be read, and the previous record is left in place. `2` means bad
arguments.

| Environment variable | Default | Used by |
|---|---|---|
| `XDG_STATE_HOME` | `~/.local/state` | all: records go to `$XDG_STATE_HOME/omarchy/agents/usage/` |
| `XDG_DATA_HOME` | `~/.local/share` | `opencode`: reads `$XDG_DATA_HOME/opencode/opencode.db` and `auth.json` |
| `COPILOT_HOME` | `~/.copilot` | `copilot`: reads `$COPILOT_HOME/session-state/` |
| `HERMES_HOME` | `~/.hermes` | `hermes`: reads `$HERMES_HOME/state.db` |
| `OMARCHY_PATH` | `/usr/share/omarchy` | `bin/collect`, `opencode`: where Omarchy's packaged collectors live |

## How it works

`Main.qml` runs Omarchy's `omarchy-agent-usage-update` and this plugin's
`bin/collect` side by side on every refresh, with the same flags. Each
collector writes its usage record, `Main.qml` watches the usage folder and
loads each record through `Agent.qml`, and `Panel.qml` draws the bar icon and
the panel.

## Accuracy

The bundled collectors follow the conventions of Omarchy's own: output
includes reasoning tokens, a day is a local date, and limits are a fraction
from 0 to 1. The details that are easy to get wrong:

- **OpenCode.** 2.x sessions migrated from 1.x live in both tables, and each
  session is counted once. A session's totals also include calls that leave
  no message row (the title request), and that remainder is counted on the
  session's own model. Checked against `session_v2` totals: equal for every
  model.
- **Copilot.** `inputTokens` already includes cache reads and writes, and
  `outputTokens` already includes reasoning. A subagent's calls already appear
  as their own usage records. None of these is added twice. Sessions from CLIs
  older than per-call records (1.0.86 and earlier) fall back to the session's
  shutdown snapshot. Premium requests come from the session's accounting, not
  from summing per-call costs. Checked against the shutdown snapshots: equal.
- **Hermes.** `session_model_usage` includes auxiliary calls (title
  generation, background review) that the session totals leave out, so it is
  the source. A subagent's opening turn is not counted as a prompt. Checked
  with SQL and with a second, independent implementation: equal.

## Privacy

Everything is read and computed on your machine. The bundled collectors open
their sources read-only and count tokens, messages and sessions. They never
read prompt or response text, and the records hold only numbers, model names
and plan names. Two collectors make network requests, both to the service the
quota belongs to:

- `copilot` asks `api.github.com` for your quota with the token `gh` already
  holds.
- `opencode` asks `opencode.ai` for OpenCode Go limits when you are signed in
  to Go.

Omarchy's own collectors do the same for Claude, Codex and Fireworks.

## Troubleshooting

These issues live in Omarchy 4.0.5's packaged collectors, not in this plugin.
They were found while checking this plugin's numbers.

- **Codex limits flicker to "account/read".** `codex app-server` 0.163 holds
  the answer to `account/read` when the request arrives while it is still
  loading the account, and only sends it with the next request. The collector
  gives up after 4 s (5 failures in 6 runs). The patch in
  [`patches/`](patches/) sends both requests before waiting (6 in 6). It
  edits a packaged file, so reapply it after Omarchy updates:
  `sudo patch /usr/bin/omarchy-agent-usage-codex < patches/codex-account-read-race.patch`.
- **Claude output tokens read about 5% low.** A message spans several
  transcript lines that share its id. The collector keeps the first line,
  whose usage can be partial.
- **OpenCode 2.x sessions on Anthropic or OpenAI providers** are invisible to
  the Claude and Codex collectors, which read only the 1.x table. Until they
  each read `session_message`, the OpenCode view counts that provider's 2.x-only sessions, named
  `<model> · <provider>`.
- **`codex exec --ephemeral`** saves no session, so that usage never reaches
  the Codex view.

To see why a bundled collector fails, run it with `--print` (see
[Collectors](#collectors)), or run `bin/collect --json` to see which one
failed. The panel writes warnings to the shell log under three names:

| Log name | What |
|---|---|
| `agents` | Errors from Omarchy's collectors, and records that could not be read. |
| `agent-usage` | Errors from the bundled collectors (`bin/collect`). |
| `agents/sync` | Errors from syncing snapshots from other machines. |

## Development

```bash
make test     # unit tests (synthetic data only)
node tests/qml-refresh.cjs  # panel behavior checks (requires Node.js)
make check    # lint (Python, shell, QML), tests, manifest validation
make dev      # install into ~/.config/omarchy/plugins and restart the shell
```

`make check` and `make dev` need Omarchy. `make test` needs only Python 3.11
or newer. [CONTRIBUTING.md](CONTRIBUTING.md) covers the layout, the rules
every collector keeps and how to release. [CHANGELOG.md](CHANGELOG.md) lists
what changed in each version, and [DEVLOG.md](DEVLOG.md) records what was
found and decided along the way.

## License

MIT. The panel (`Panel.qml`, `Main.qml`, `Agent.qml`) and the agent marks in
`assets/` (the OpenCode, Copilot and Hermes ones from Omarchy's `quattro`
branch) come from [Omarchy](https://github.com/omacom/omarchy), © David
Heinemeier Hansson. The collectors, the runner and the changes are © 2026
Pedro Henrique Braz Moreira. See [LICENSE](LICENSE).
