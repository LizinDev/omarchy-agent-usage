import json
import os
import select
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

PATCH = Path(__file__).resolve().parents[1] / "patches/codex-account-read-race.patch"


class CodexPatchTests(unittest.TestCase):
  def test_batched_replies_on_open_pipe(self):
    added = [line[1:] for line in PATCH.read_text().splitlines() if line.startswith("+") and not line.startswith("+++")]
    end = next(i for i, line in enumerate(added) if line.startswith("    # codex"))
    namespace = {"json": json, "select": select, "time": time, "os": os}
    exec("\n".join(added[:end]), namespace)
    reader, writer = os.pipe()
    with os.fdopen(reader) as stdout, os.fdopen(writer, "wb") as stdin:
      stdin.write(b'{"id":3}\nnull\n{"id":2}\n')
      stdin.flush()
      answers = namespace["await_answers"](SimpleNamespace(stdout=stdout), {2, 3}, timeout=0.1)
      self.assertEqual(set(answers), {2, 3})
