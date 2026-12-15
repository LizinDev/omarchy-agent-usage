# Usage record format

A **collector** is a script named `omarchy-agent-usage-<agent>` that reads one
coding agent's usage and writes one **usage record**: a JSON object that the
panel draws. The format is Omarchy's own (the built-in Agents panel defines
it). This page lists the fields so you can check a record, write a collector or
read the files from another program.

## Terms

| Term | Meaning |
|---|---|
| agent | A coding agent CLI, such as Claude Code or Codex. |
| agent id | The agent's short name in file names, settings and the record's `id`: `claude`, `codex`, `agy` (Antigravity CLI), `fireworks`, `opencode`, `copilot`, `hermes`. |
| provider | The service that owns the agent's plan and quota (Anthropic, OpenAI, Google, GitHub, OpenCode). |
| limit | One quota window of a plan, such as the 5-hour session or the week. |

## Where records live

Every record ends up in `$XDG_STATE_HOME/omarchy/agents/usage/<agent>.json`
(by default `~/.local/state/omarchy/agents/usage/`). Omarchy's
`omarchy-agent-usage-update` puts the records of Omarchy's collectors there.
The bundled collectors write their own: they write a temporary file in the
same folder and rename it, so a reader never sees half a record. With
`--print` a bundled collector prints the record to standard output and writes
nothing.

## Example

A Hermes record from a synthetic `state.db` (`--print`, trimmed to two of the
seven `recentDays`):

```json
{
  "schemaVersion": 1,
  "id": "hermes",
  "name": "Hermes",
  "updatedAt": "2026-12-14T23:56:41.287665+00:00",
  "ready": true,
  "tierLabel": "Anthropic · $0.42 / 30d",
  "usageStatusText": "",
  "authHelpText": "",
  "limits": [],
  "hasLocalStats": true,
  "hasPromptStats": true,
  "todayPrompts": 1,
  "todaySessions": 1,
  "todayTotalTokens": 7300,
  "todayTokensByModel": { "claude-sonnet-4-6": 7300 },
  "recentDays": [
    { "date": "2026-12-13", "messageCount": 0 },
    { "date": "2026-12-14", "messageCount": 7300 }
  ],
  "modelUsage": {
    "claude-sonnet-4-6": {
      "inputTokens": 1200,
      "outputTokens": 300,
      "cacheReadInputTokens": 5000,
      "cacheCreationInputTokens": 800
    }
  },
  "totalPrompts": 1,
  "totalSessions": 1,
  "activeDays": 1,
  "activeDates": ["2026-12-14"]
}
```

## Record fields

Every collector writes the fields marked "always". The fields marked "local
stats" are present when the collector counted the agent's local files. A
collector that found no data may write only the "always" fields, with
`hasLocalStats: false`.

| Field | Type | When | Meaning |
|---|---|---|---|
| `schemaVersion` | integer | always | Format version. Always `1`. |
| `id` | string | always | The agent id. Matches the file name. |
| `name` | string | always | Display name, for example `Claude`, `Codex`, `Gemini` (for `agy`), `OpenCode`, `Copilot`, `Hermes`. |
| `updatedAt` | string | always | When the record was built, ISO 8601 in UTC. |
| `ready` | boolean | always | `true` when the agent's data source exists on this machine. The bundled Copilot collector always writes `true`. |
| `tierLabel` | string | always | Plan name or cost summary, such as `Pro`, `Go · $1.20 / 30d`. Empty when unknown. |
| `usageStatusText` | string | always | Why the limits are missing, for display. Empty when they loaded. |
| `authHelpText` | string | always | What to run to sign in, for display. Empty when signed in. |
| `limits` | array of [limit](#limit-fields) | always | The plan's quota windows. Empty when the agent has no quota source. |
| `hasLocalStats` | boolean | always | `true` when the token and session fields below were counted. |
| `hasPromptStats` | boolean | always | `true` when prompt counts are meaningful for this agent. |
| `todayPrompts` | integer | local stats | Prompts typed today (local date). |
| `todaySessions` | integer | local stats | Sessions with activity today. |
| `todayTotalTokens` | integer | local stats | Tokens used today: input, output (including reasoning) and cache. |
| `todayTokensByModel` | object | local stats | Today's tokens, keyed by model name. |
| `recentDays` | array | local stats | The last 7 local dates, oldest first: `{"date": "YYYY-MM-DD", "messageCount": <tokens>}`. `messageCount` holds tokens, not messages. |
| `modelUsage` | object | local stats | All-time tokens keyed by model name: `inputTokens`, `outputTokens`, `cacheReadInputTokens`, `cacheCreationInputTokens` (integers). |
| `totalPrompts` | integer | local stats | All-time prompts. |
| `totalSessions` | integer | local stats | All-time sessions. |
| `activeDays` | integer | local stats | Number of local dates with any usage. |
| `activeDates` | array of strings | local stats | Those dates, `YYYY-MM-DD`, sorted. |

Some collectors add fields of their own:

| Field | Type | Written by | Meaning |
|---|---|---|---|
| `accountName` | string | Omarchy's `claude`, `codex`, `agy` | Signed-in account, usually an email address. |
| `limitsStale` | boolean | Omarchy's `claude`, `codex`, `agy` | `true` when `limits` come from the collector's cache because the provider could not be reached. |
| `limitsFetchedAt` | integer | Omarchy's `claude`, `codex`, `agy` | When the provider last answered, in Unix milliseconds. `0` when never. |
| `retryAdvised` | boolean | Omarchy's `claude`, `codex`, `agy` | `true` when the failure looked temporary (network, rate limit). |
| `resetCredits` | object | Omarchy's `codex` | Codex reset credits: `available` (integer), `nextExpiresAt` (ISO 8601). |
| `premiumRequests30d` | number | bundled `copilot` | Copilot premium requests in the last 30 days, from the session accounting. |
| `balance` | object | prepaid agents | A credit ledger instead of rate limits: `remaining` and `funded` (numbers), `spent` (number), `currency` (string, default `USD`), `estimated` (boolean). The panel shows it in place of limits. A record whose `remaining` is missing or negative is treated as having no balance. |
| `scope` | string | collectors whose numbers come from an account | `"device"` (the default) or `"account"`. When syncing from other machines, device numbers are added up and account numbers take the largest value, so a shared account is not counted twice. |

Collectors can add other fields (newer Omarchy collectors write `accounts`, for
example). A reader should ignore fields it does not know.

## Limit fields

| Field | Type | Meaning |
|---|---|---|
| `label` | string | The window, for example `Session (5-hour)`, `Weekly (7-day)`, `Monthly (30-day)`, `5h window`, `Premium requests (monthly)`. The panel reads the window length from it. |
| `title` | string, optional | The quota's own name when it is not a general window, for example a per-model quota or `Premium requests`. |
| `percent` | number | Share used, as a fraction from `0` to `1` (not 0 to 100). |
| `resetsAt` | string or null | When the window resets, ISO 8601. Empty or `null` when unknown. |

## Rules for collectors

- Write valid JSON with finite numbers only (`NaN` and `Infinity` are not
  JSON). The bundled collectors use `json.dumps(..., allow_nan=False)`.
- Count numbers, never text: a record holds token counts, model names and plan
  names, never prompt or response text.
- If the source cannot be read, exit non-zero and leave the previous record in
  place.

[CONTRIBUTING.md](../CONTRIBUTING.md#collectors) has the full rules.

## Run receipt

`bin/collect --json` prints one JSON object on standard output when the run
ends:

```json
{
  "schema": 1,
  "ok": false,
  "error": {"code": "collector_failed", "message": "Collector failed: copilot."},
  "result": {
    "collectors": [
      {"id": "copilot", "status": "failed", "exit_code": 1},
      {"id": "hermes", "status": "ok", "exit_code": 0},
      {"id": "opencode", "status": "owned_by_native", "exit_code": null}
    ],
    "unmatched": []
  }
}
```

| Field | Type | Meaning |
|---|---|---|
| `schema` | integer | Output version. Always `1`. |
| `ok` | boolean | `true` when every collector that ran succeeded. |
| `error` | object, only when `ok` is `false` | `code` and `message`, a plain sentence. `collector_failed` names the failed collectors. `usage` means bad arguments (exit `2`, no `result`). |
| `result.collectors` | array | One entry per bundled collector, by id. |
| `result.collectors[].id` | string | The agent id. |
| `result.collectors[].status` | string | `ok`, `failed`, `excluded` (left out by `--except` or by naming other agents) or `owned_by_native` (Omarchy ships this collector, so the bundled one stepped aside). |
| `result.collectors[].exit_code` | integer or null | The collector's exit code. `null` when it did not run. |
| `result.unmatched` | array of strings | Agent ids you named that match no bundled collector, such as `claude`. Each id appears once. |

## Cached records

`bin/collect --cached [--json] [agent...]` prints the records in the usage
folder without running a collector:

```json
{
  "schema": 1,
  "ok": false,
  "error": {"code": "record_unavailable", "message": "No usable record for: codex."},
  "result": {
    "agents": [
      {
        "id": "claude",
        "limits": [
          {"label": "Session (5-hour)", "percent": 0.53, "resetsAt": "2026-12-15T03:10:00+00:00"}
        ],
        "limitsFetchedAt": 1797292462433,
        "stale": false
      }
    ],
    "errors": {"codex": "no record"}
  }
}
```

| Field | Type | Meaning |
|---|---|---|
| `schema` | integer | Output version. Always `1`. |
| `ok` | boolean | `true` when every requested record was read. |
| `error` | object, only when `ok` is `false` | `code` and `message`, a plain sentence. `record_unavailable`: a requested record is missing or invalid (exit `3`). `storage_unavailable`: the record folder cannot be read, for example because the path is a file (exit `1`, no `result`). With named agents only the records themselves are opened, so the folder needs search (`x`) permission but not read permission. `usage`: bad arguments (exit `2`, no `result`); the message names the bad argument. |
| `result.agents` | array | One entry per record that was read, in the order asked (by id when no agent was named). |
| `result.agents[].id` | string | The agent id. |
| `result.agents[].limits` | array of [limits](#limit-fields) | As written in the record. |
| `result.agents[].limitsFetchedAt` | integer or null | When the provider last answered, in Unix milliseconds. `null` when the record does not say or the value is not a time (not a positive number, or after the year 9999). The bundled collectors do not write it, so theirs is always `null`. This is the provider's time, not the file's: use it to judge how old the limits are. |
| `result.agents[].stale` | boolean | `true` when the record says its limits came from a cache (`limitsStale` or `stale`). |
| `result.errors` | object | Agent id to reason: `no record`, or `invalid record: <why>`. A record is invalid when it is not JSON, its `id` does not match the file name, or `limits` is not a list of objects. |

The exit code is `0` when every requested record was read (also when the
folder does not exist yet, with an empty result), `1` when the folder cannot be
read, `2` for bad arguments and `3` when a requested record is missing or
invalid. A bad record only adds its own entry to `result.errors`: the other
records are still printed.
