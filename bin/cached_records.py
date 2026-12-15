"""Print the last-known usage records without running any collector.

Called by `bin/collect --cached [--json] [agent...]`, which validates the
arguments first. argv: <usage dir> [agent...]. With no agent, every record in
the folder is read.

Prints one JSON object (docs/usage-record.md, "Cached records"). Exit 0 when
every requested record was read, 3 when one is missing or invalid.
"""

import json
import math
import sys
from pathlib import Path

EXIT_UNAVAILABLE = 3


def observed_at(record: dict) -> int | None:
  # The provider's own answer time, never the file's mtime: a collector that
  # rewrites old cached limits must not make them look fresh.
  stamp = record.get("limitsFetchedAt")
  if type(stamp) not in (int, float) or not math.isfinite(stamp) or stamp <= 0:
    return None
  return int(stamp)


def read_record(path: Path, agent: str) -> dict:
  try:
    record = json.loads(path.read_text())
    json.dumps(record, allow_nan=False)  # NaN and Infinity are not JSON
  except FileNotFoundError:
    raise LookupError("no record") from None
  except (OSError, UnicodeError, ValueError) as exc:
    raise ValueError(f"invalid record: {exc}") from None
  if not isinstance(record, dict) or record.get("id") != agent:
    raise ValueError("invalid record: missing or mismatched agent id")
  limits = record.get("limits")
  if not isinstance(limits, list) or not all(isinstance(limit, dict) for limit in limits):
    raise ValueError("invalid record: invalid limits list")
  return {
    "id": agent,
    "limits": limits,
    "limitsFetchedAt": observed_at(record),
    "stale": record.get("limitsStale") is True or record.get("stale") is True,
  }


def main(argv: list[str]) -> int:
  folder = Path(argv[0])
  agents = list(dict.fromkeys(argv[1:]))
  if not agents and folder.is_dir():
    agents = sorted(p.stem for p in folder.glob("*.json") if not p.name.startswith("."))
  result: dict = {"agents": [], "errors": {}}
  for agent in agents:
    try:
      result["agents"].append(read_record(folder / f"{agent}.json", agent))
    except (LookupError, ValueError) as exc:
      result["errors"][agent] = str(exc)
  out: dict = {"schema": 1, "ok": not result["errors"]}
  if result["errors"]:
    names = ", ".join(result["errors"])
    out["error"] = {"code": "record_unavailable", "message": f"No usable record for: {names}."}
  out["result"] = result
  print(json.dumps(out, allow_nan=False))
  return EXIT_UNAVAILABLE if result["errors"] else 0


if __name__ == "__main__":
  sys.exit(main(sys.argv[1:]))
