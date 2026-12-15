"""Print the last-known usage records without running any collector.

Called by `bin/collect --cached [--json] [agent...]`, which validates the
arguments first. argv: <usage dir> [agent...]. With no agent, every record in
the folder is read.

Prints one JSON object (docs/usage-record.md, "Cached records"). Exit 0 when
every requested record was read, 1 when the folder cannot be read, 3 when a
requested record is missing or invalid.
"""

import json
import math
import os
import stat
import sys
from pathlib import Path

EXIT_STORAGE = 1
EXIT_UNAVAILABLE = 3

# Unix milliseconds of 9999-12-31T23:59:59Z. A larger time is not a real
# observation, and bounding it keeps huge integers away from float math.
MAX_STAMP_MS = 253402300799999


class StorageError(Exception):
  pass


def observed_at(record: dict) -> int | None:
  # The provider's own answer time, never the file's mtime: a collector that
  # rewrites old cached limits must not make them look fresh.
  stamp = record.get("limitsFetchedAt")
  if type(stamp) is float and not math.isfinite(stamp):
    return None
  if type(stamp) not in (int, float) or not 0 < stamp <= MAX_STAMP_MS:
    return None
  return int(stamp)


def read_record(path: Path, agent: str) -> dict:
  try:
    record = json.loads(path.read_text())
    json.dumps(record, allow_nan=False)  # NaN and Infinity are not JSON
  except FileNotFoundError:
    raise LookupError("no record") from None
  except RecursionError:
    raise ValueError("invalid record: nested too deeply") from None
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


def record_folder(folder: Path, inventory: bool) -> list[str] | None:
  """Check the record folder; None when it does not exist.

  With inventory, list the agent ids that have a record. Without it, only
  check that the named records can be opened: that needs search permission on
  the folder, not permission to list it."""
  try:
    if not stat.S_ISDIR(folder.stat().st_mode):
      raise StorageError(f"{folder} is not a directory")
    if not inventory:
      if not os.access(folder, os.X_OK):
        raise StorageError(f"{folder}: Permission denied")
      return []
    with os.scandir(folder) as entries:
      names = [entry.name for entry in entries]
  except FileNotFoundError:
    return None
  except OSError as exc:
    raise StorageError(f"{folder}: {exc.strerror or exc}") from None
  return sorted(name[:-5] for name in names if name.endswith(".json") and not name.startswith("."))


def main(argv: list[str]) -> int:
  folder = Path(argv[0])
  agents = list(dict.fromkeys(argv[1:]))
  try:
    found = record_folder(folder, inventory=not agents)
  except StorageError as exc:
    error = {"code": "storage_unavailable", "message": f"Cannot read the record folder: {exc}."}
    print(json.dumps({"schema": 1, "ok": False, "error": error}))
    return EXIT_STORAGE
  if not agents:
    agents = found or []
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
