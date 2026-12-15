import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1] / "bin" / "collect"


class CollectRunnerTests(unittest.TestCase):
  """bin/collect, against an empty home: no agent data, no network."""

  def run_collect(self, *args, native=()):
    with tempfile.TemporaryDirectory() as tmp:
      tmp = Path(tmp)
      (tmp / "omarchy" / "bin").mkdir(parents=True)
      for agent in native:
        (tmp / "omarchy" / "bin" / f"omarchy-agent-usage-{agent}").touch()
      env = dict(os.environ, HOME=str(tmp / "home"), XDG_STATE_HOME=str(tmp / "state"),
                 XDG_DATA_HOME=str(tmp / "data"), OMARCHY_PATH=str(tmp / "omarchy"),
                 HERMES_HOME=str(tmp / "hermes"), COPILOT_HOME=str(tmp / "copilot"))
      subprocess.run(["bash", str(RUNNER), *args], env=env, capture_output=True, timeout=60)
      usage = tmp / "state" / "omarchy" / "agents" / "usage"
      return sorted(p.stem for p in usage.glob("*.json")) if usage.is_dir() else []

  def test_every_bundled_collector_runs(self):
    # Copilot has no session directory here, so it fails and writes nothing,
    # exactly as it keeps a last good record when its source is unreadable.
    self.assertEqual(self.run_collect(), ["hermes", "opencode"])

  def test_a_collector_omarchy_ships_takes_over_its_record(self):
    self.assertEqual(self.run_collect(native=("opencode",)), ["hermes"])

  def test_except_and_named_agents_follow_the_packaged_runner(self):
    self.assertEqual(self.run_collect("--except", "hermes"), ["opencode"])
    self.assertEqual(self.run_collect("hermes"), ["hermes"])


  def test_except_without_an_agent_is_a_usage_error(self):
    for args in (["--except"], ["--except", "--limits-only"]):
      proc = subprocess.run(["bash", str(RUNNER), *args], capture_output=True, text=True, timeout=60)
      self.assertEqual(proc.returncode, 2, args)
      self.assertIn("needs an agent name", proc.stderr)


class CollectInterfaceTests(unittest.TestCase):
  """--help, --json and --cached, with stub collectors copied next to bin/collect."""

  STUB = (
    "import os, pathlib, sys\n"
    "agent = pathlib.Path(sys.argv[0]).name.removeprefix('omarchy-agent-usage-')\n"
    "pathlib.Path(os.environ['MARKS'], agent).write_text(' '.join(sys.argv[1:]))\n"
    "print('stdout of', agent)\n"
    "sys.exit(int(os.environ.get('FAIL_' + agent.upper(), '0')))\n"
  )

  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    root = Path(self.tmp.name)
    self.bin = root / "bin"
    self.bin.mkdir()
    shutil.copy(RUNNER, self.bin / "collect")
    shutil.copy(RUNNER.parent / "cached_records.py", self.bin / "cached_records.py")
    for agent in ("copilot", "hermes", "opencode"):
      (self.bin / f"omarchy-agent-usage-{agent}").write_text(self.STUB)
    self.marks = root / "marks"
    self.marks.mkdir()
    (root / "omarchy" / "bin").mkdir(parents=True)
    self.usage = root / "state" / "omarchy" / "agents" / "usage"
    self.env = dict(os.environ, HOME=str(root / "home"), XDG_STATE_HOME=str(root / "state"),
                    OMARCHY_PATH=str(root / "omarchy"), MARKS=str(self.marks))

  def tearDown(self):
    self.tmp.cleanup()

  def collect(self, *args, **env):
    return subprocess.run(["bash", str(self.bin / "collect"), *args], env=dict(self.env, **env),
                          capture_output=True, text=True, timeout=60)

  def ran(self):
    return sorted(p.name for p in self.marks.iterdir())

  def record(self, agent, **fields):
    self.usage.mkdir(parents=True, exist_ok=True)
    (self.usage / f"{agent}.json").write_text(json.dumps({"id": agent, "limits": [], **fields}))

  def test_help_runs_nothing(self):
    for args in (["--help"], ["-h"], ["--force", "--help"], ["--cached", "--help"]):
      proc = self.collect(*args)
      self.assertEqual(proc.returncode, 0, args)
      self.assertTrue(proc.stdout.startswith("usage: collect"), args)
      self.assertEqual(self.ran(), [], args)
    self.assertFalse(self.usage.exists())

  def test_unknown_option_is_a_usage_error(self):
    proc = self.collect("--bogus")
    self.assertEqual(proc.returncode, 2)
    self.assertEqual(proc.stdout, "")
    self.assertEqual(proc.stderr.count("\n"), 1)
    self.assertIn("unknown option: --bogus", proc.stderr)
    self.assertEqual(self.ran(), [])
    proc = self.collect("--bogus", "--json")
    self.assertEqual(proc.returncode, 2)
    self.assertEqual(json.loads(proc.stdout)["error"]["code"], "usage")
    for args in (["../x"], ["--except", "a/b"], ["--cached", "--force"], ["--cached", "--except", "hermes"]):
      self.assertEqual(self.collect(*args).returncode, 2, args)
    self.assertEqual(self.ran(), [])

  def test_without_json_output_is_unchanged(self):
    proc = self.collect("--limits-only", "hermes")
    self.assertEqual(proc.returncode, 0)
    self.assertEqual(proc.stdout, "stdout of hermes\n")
    self.assertEqual((self.marks / "hermes").read_text(), "--limits-only")

  def test_json_receipt(self):
    (self.bin.parent / "omarchy" / "bin" / "omarchy-agent-usage-opencode").touch()
    proc = self.collect("--json", "--force", "--except", "copilot", "hermes", "opencode", "claude")
    self.assertEqual(proc.returncode, 0, proc.stderr)
    out = json.loads(proc.stdout)
    self.assertEqual(out, {"schema": 1, "ok": True, "result": {
      "collectors": [
        {"id": "copilot", "status": "excluded", "exit_code": None},
        {"id": "hermes", "status": "ok", "exit_code": 0},
        {"id": "opencode", "status": "owned_by_native", "exit_code": None},
      ],
      "unmatched": ["claude"]}})
    self.assertIn("stdout of hermes", proc.stderr)
    self.assertEqual(self.ran(), ["hermes"])

  def test_json_receipt_names_the_failed_collector(self):
    proc = self.collect("--json", FAIL_COPILOT="4")
    self.assertEqual(proc.returncode, 1)
    out = json.loads(proc.stdout)
    self.assertFalse(out["ok"])
    self.assertEqual(out["error"]["code"], "collector_failed")
    self.assertIn("copilot", out["error"]["message"])
    self.assertEqual(out["result"]["unmatched"], [])
    self.assertEqual([(c["id"], c["status"], c["exit_code"]) for c in out["result"]["collectors"]],
                     [("copilot", "failed", 4), ("hermes", "ok", 0), ("opencode", "ok", 0)])

  def test_cached_reads_records_without_running_collectors(self):
    limit = {"label": "Session (5-hour)", "percent": 0.4, "resetsAt": ""}
    self.record("claude", limits=[limit], limitsFetchedAt=1765000000000, limitsStale=True)
    self.record("hermes", tierLabel="x")
    (self.usage / ".hermes.abc").write_text("partial")
    proc = self.collect("--cached", "--json")
    self.assertEqual(proc.returncode, 0, proc.stderr)
    self.assertEqual(json.loads(proc.stdout), {"schema": 1, "ok": True, "result": {
      "agents": [
        {"id": "claude", "limits": [limit], "limitsFetchedAt": 1765000000000, "stale": True},
        {"id": "hermes", "limits": [], "limitsFetchedAt": None, "stale": False},
      ],
      "errors": {}}})
    self.assertEqual(self.ran(), [])
    self.assertEqual(self.collect("--cached", "hermes").returncode, 0)

  def test_cached_missing_or_invalid_record_exits_3(self):
    self.record("hermes")
    (self.usage / "codex.json").write_text("{not json")
    self.record("agy", id="other")
    proc = self.collect("--cached", "--json", "hermes", "codex", "agy", "copilot")
    self.assertEqual(proc.returncode, 3)
    out = json.loads(proc.stdout)
    self.assertFalse(out["ok"])
    self.assertEqual(out["error"]["code"], "record_unavailable")
    self.assertEqual([a["id"] for a in out["result"]["agents"]], ["hermes"])
    self.assertEqual(out["result"]["errors"]["copilot"], "no record")
    self.assertTrue(out["result"]["errors"]["codex"].startswith("invalid record"))
    self.assertIn("mismatched agent id", out["result"]["errors"]["agy"])

  def test_cached_with_no_records_is_empty(self):
    proc = self.collect("--cached")
    self.assertEqual(proc.returncode, 0)
    self.assertEqual(json.loads(proc.stdout)["result"], {"agents": [], "errors": {}})


if __name__ == "__main__":
  unittest.main()
