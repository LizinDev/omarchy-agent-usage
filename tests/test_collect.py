import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1] / "bin" / "collect"
# The collectors this plugin ships. The tests replace them with stubs.
BUNDLED = ["copilot", "hermes", "opencode"]


def bundled_collectors():
  return sorted(p.name.removeprefix("omarchy-agent-usage-") for p in RUNNER.parent.glob("omarchy-agent-usage-*"))


class CollectInterfaceTests(unittest.TestCase):
  """bin/collect with stub collectors copied next to it. No real collector runs
  and every home, state and Omarchy path points into a temporary folder."""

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
    for agent in bundled_collectors():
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
    native = self.bin.parent / "omarchy/bin/omarchy-agent-usage-opencode"
    native.touch(mode=0o755)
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


  def test_bundle_ships_the_expected_collectors(self):
    self.assertEqual(bundled_collectors(), BUNDLED)

  def test_directory_cannot_own_a_record(self):
    (self.bin.parent / "omarchy/bin/omarchy-agent-usage-hermes").mkdir()
    self.assertEqual(self.collect("hermes").returncode, 0)
    self.assertEqual(self.ran(), ["hermes"])

  def test_collector_runs_in_isolated_python(self):
    (self.bin / "omarchy-agent-usage-hermes").write_text("import sys; sys.exit(not sys.flags.isolated)")
    self.assertEqual(self.collect("hermes").returncode, 0)

  def test_every_bundled_collector_runs(self):
    self.assertEqual(self.collect().returncode, 0)
    self.assertEqual(self.ran(), bundled_collectors())

  def test_a_collector_omarchy_ships_takes_over_its_record(self):
    native = self.bin.parent / "omarchy/bin/omarchy-agent-usage-opencode"
    native.touch(mode=0o755)
    self.assertEqual(self.collect().returncode, 0)
    self.assertEqual(self.ran(), ["copilot", "hermes"])

  def test_except_and_named_agents_follow_the_packaged_runner(self):
    self.assertEqual(self.collect("--except", "hermes").returncode, 0)
    self.assertEqual(self.ran(), ["copilot", "opencode"])
    for mark in self.marks.iterdir():
      mark.unlink()
    self.assertEqual(self.collect("hermes").returncode, 0)
    self.assertEqual(self.ran(), ["hermes"])

  def test_except_without_an_agent_is_a_usage_error(self):
    for args in (["--except"], ["--except", "--limits-only"]):
      proc = self.collect(*args)
      self.assertEqual(proc.returncode, 2, args)
      self.assertIn("needs an agent name", proc.stderr)
    self.assertEqual(self.ran(), [])

  def test_usage_error_json_names_the_argument(self):
    proc = self.collect("--json", '--bo"g\\us')
    self.assertEqual(proc.returncode, 2)
    self.assertEqual(json.loads(proc.stdout), {"schema": 1, "ok": False, "error": {
      "code": "usage", "message": 'Unknown option: --bo"g\\us (see --help).'}})

  def test_cached_usage_error_is_json_without_json_flag(self):
    for args in (["--cached", "--force"], ["--force", "--cached"], ["--cached", "../x"], ["--bogus", "--cached"]):
      proc = self.collect(*args)
      self.assertEqual(proc.returncode, 2, args)
      self.assertEqual(proc.stderr.count("\n"), 1, args)
      out = json.loads(proc.stdout)
      self.assertEqual((out["ok"], out["error"]["code"]), (False, "usage"), args)
      self.assertNotIn("result", out)
    self.assertIn("--bogus", json.loads(self.collect("--cached", "--bogus").stdout)["error"]["message"])
    self.assertEqual(self.ran(), [])

  def test_json_receipt_lists_an_unmatched_id_once(self):
    proc = self.collect("--json", "claude", "hermes", "claude", "hermes")
    self.assertEqual(proc.returncode, 0, proc.stderr)
    self.assertEqual(json.loads(proc.stdout)["result"]["unmatched"], ["claude"])

  def test_cached_storage_that_is_not_a_folder_is_an_error(self):
    state = Path(self.tmp.name) / "state-file"
    state.write_text("")
    for env in ({"XDG_STATE_HOME": str(state)}, {"XDG_STATE_HOME": "/dev/null"}):
      for args in (["--cached"], ["--cached", "--json", "hermes"]):
        proc = self.collect(*args, **env)
        self.assertEqual(proc.returncode, 1, (env, args))
        out = json.loads(proc.stdout)
        self.assertEqual((out["ok"], out["error"]["code"]), (False, "storage_unavailable"), (env, args))
        self.assertNotIn("result", out)
    self.usage.parent.mkdir(parents=True)
    self.usage.write_text("")
    self.assertEqual(self.collect("--cached").returncode, 1)

  @unittest.skipIf(os.geteuid() == 0, "root reads any folder")
  def test_cached_unreadable_folder_is_an_error(self):
    self.record("hermes")
    self.usage.chmod(0)
    try:
      proc = self.collect("--cached")
    finally:
      self.usage.chmod(stat.S_IRWXU)
    self.assertEqual(proc.returncode, 1)
    self.assertEqual(json.loads(proc.stdout)["error"]["code"], "storage_unavailable")

  @unittest.skipIf(os.geteuid() == 0, "root reads any folder")
  def test_cached_named_agent_needs_only_search_permission(self):
    self.record("hermes")
    try:
      self.usage.chmod(stat.S_IXUSR)  # can open a known name, cannot list
      named, listed = self.collect("--cached", "hermes"), self.collect("--cached")
      self.usage.chmod(0)
      unsearchable = self.collect("--cached", "hermes")
    finally:
      self.usage.chmod(stat.S_IRWXU)
    self.assertEqual(named.returncode, 0, named.stdout)
    self.assertEqual([a["id"] for a in json.loads(named.stdout)["result"]["agents"]], ["hermes"])
    for proc in (listed, unsearchable):
      self.assertEqual(proc.returncode, 1, proc.stdout)
      self.assertEqual(json.loads(proc.stdout)["error"]["code"], "storage_unavailable")

  def test_cached_bad_record_does_not_hide_the_others(self):
    self.record("hermes", limitsFetchedAt=1765000000000)
    (self.usage / "opencode.json").write_text('{"id": "opencode", "limits": [], "limitsFetchedAt": 1' + "0" * 400 + "}")
    self.record("claude", limitsFetchedAt=1e300)
    (self.usage / "copilot.json").write_text('{"id": "copilot", "limits": [], "x": ' + "[" * 100000 + "]" * 100000 + "}")
    proc = self.collect("--cached")
    self.assertEqual(proc.returncode, 3, proc.stderr)
    out = json.loads(proc.stdout)
    self.assertEqual([(a["id"], a["limitsFetchedAt"]) for a in out["result"]["agents"]],
                     [("claude", None), ("hermes", 1765000000000), ("opencode", None)])
    self.assertEqual(out["result"]["errors"], {"copilot": "invalid record: nested too deeply"})

if __name__ == "__main__":
  unittest.main()
