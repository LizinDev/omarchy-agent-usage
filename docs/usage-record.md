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
