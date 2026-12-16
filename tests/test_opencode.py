import contextlib
import datetime as dt
import importlib.util
import io
import json
import math
import os
import sqlite3
import tempfile
import time
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "bin" / "omarchy-agent-usage-opencode"
SPEC = importlib.util.spec_from_loader("opencode_collector", SourceFileLoader("opencode_collector", str(SCRIPT)))
COLLECTOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(COLLECTOR)

NOW_MS = int(time.time() * 1000)


def tokens(i, o, r=0, read=0, write=0):
  return {"input": i, "output": o, "reasoning": r, "cache": {"read": read, "write": write}}


class OpenCodeTests(unittest.TestCase):
  def test_invalid_numbers_and_unrepresentable_dates(self):
    for value in ("bad", "NaN", "Infinity", "-Infinity", 10**400):
      self.assertEqual(COLLECTOR.finite_number(value), 0)
      self.assertEqual(COLLECTOR.number(value), 0)
    self.assertEqual(COLLECTOR.local_day(1e300), COLLECTOR.local_day(None))

  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.db = Path(self.tmp.name) / "opencode.db"
    self.conn = sqlite3.connect(self.db)
    self.conn.executescript("""
      CREATE TABLE message (id TEXT, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT);
      CREATE TABLE session_v2 (id TEXT, model TEXT, tokens_input INTEGER, tokens_output INTEGER,
        tokens_reasoning INTEGER, tokens_cache_read INTEGER, tokens_cache_write INTEGER, cost REAL,
        time_created INTEGER, time_updated INTEGER);
      CREATE TABLE session_message (id TEXT, session_id TEXT, type TEXT, seq INTEGER,
        time_created INTEGER, time_updated INTEGER, data TEXT);
    """)
    # Packaged collectors that only know the 1.x table.
    self.omarchy = Path(self.tmp.name) / "omarchy"
    (self.omarchy / "bin").mkdir(parents=True)
    for name in ("claude", "codex"):
      (self.omarchy / "bin" / f"omarchy-agent-usage-{name}").write_text("SELECT data FROM message\n")
    self.env = mock.patch.dict(os.environ, {"OMARCHY_PATH": str(self.omarchy)})
    self.env.start()

  def test_inaccessible_source_fails_refresh(self):
    with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.db)}), self.assertRaises(NotADirectoryError):
      COLLECTOR.build_record()

  def tearDown(self):
    self.env.stop()
    self.conn.close()
    self.tmp.cleanup()

  def v1(self, sid, role, provider, model="", toks=None, at=NOW_MS):
    data = {"role": role, "time": {"created": at}}
    if role == "user":
      data["model"] = {"providerID": provider, "modelID": model}
    else:
      data.update(providerID=provider, modelID=model, tokens=toks or tokens(0, 0))
    self.conn.execute("INSERT INTO message VALUES (?, ?, ?, ?, ?)", (f"m{time.time_ns()}", sid, at, at, json.dumps(data)))

  def v2_session(self, sid, provider, model, totals, at=NOW_MS, cost=0.0):
    i, o, r, read, write = totals
    self.conn.execute("INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (sid, json.dumps({"id": model, "providerID": provider}), i, o, r, read, write, cost, at, at))

  def v2_msg(self, sid, kind, provider="", model="", toks=None, at=NOW_MS):
    data = {"time": {"created": at}}
    if kind == "assistant":
      data.update(model={"providerID": provider, "id": model}, tokens=toks, cost=0)
    self.conn.execute("INSERT INTO session_message VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (f"s{time.time_ns()}", sid, kind, 0, at, at, json.dumps(data)))

  def scan(self):
    self.conn.commit()
    return COLLECTOR.scan_messages(self.db)

  def test_finite_number_rejects_bool(self):
    self.assertEqual(COLLECTOR.finite_number(True), 0.0)
    self.assertTrue(math.isnan(COLLECTOR.finite_number(False, math.nan)))

  def go(self, usage):
    body = json.dumps({"usage": usage}).encode()
    response = mock.MagicMock()
    response.__enter__.return_value.read.return_value = body
    with mock.patch.object(COLLECTOR.urllib.request, "urlopen", return_value=response):
      return COLLECTOR.go_limits("k")

  def test_go_limits_reads_usage_percent_when_percent_is_null(self):
    window = next(iter(COLLECTOR.GO_WINDOWS))[0]
    limits, error = self.go({window: {"percent": None, "usagePercent": 40, "resetsAt": "r"}})
    self.assertEqual((error, [limit["percent"] for limit in limits]), ("", [0.4]))

  def test_go_limits_skips_bool_percent(self):
    window = next(iter(COLLECTOR.GO_WINDOWS))[0]
    self.assertEqual(self.go({window: {"percent": True}}), ([], "OpenCode Go usage returned no windows"))

  def test_migrated_native_session_belongs_to_native_tab(self):
    self.v1("same", "assistant", "anthropic", "m", tokens(3, 1))
    self.v2_session("same", "anthropic", "m", (3, 1, 0, 0, 0))
    self.v2_msg("same", "assistant", "anthropic", "m", tokens(3, 1))
    self.assertEqual(self.scan()["modelUsage"], {})

  def test_native_upgrades_are_independent(self):
    (self.omarchy / "bin/omarchy-agent-usage-claude").write_text("SELECT * FROM session_message")
    (self.omarchy / "bin/omarchy-agent-usage-codex").write_text("pass  # SELECT * FROM session_message")
    self.v2_session("only", "openai", "m", (2, 0, 0, 0, 0))
    self.v2_msg("only", "assistant", "openai", "m", tokens(2, 0))
    self.assertIn("m · openai", self.scan()["modelUsage"])

  def test_go_credential_is_for_initial_request_only(self):
    with mock.patch.object(COLLECTOR.urllib.request, "urlopen", side_effect=OSError) as opened:
      COLLECTOR.go_limits("fixture")
    request = opened.call_args.args[0]
    self.assertEqual(request.get_header("Authorization"), "Bearer fixture")
    self.assertNotIn("Authorization", request.headers)

  def test_a_migrated_session_counts_once(self):
    self.v1("old", "user", "opencode", "big-pickle")
    self.v1("old", "assistant", "opencode", "big-pickle", tokens(100, 10, 0, 50))
    self.v2_session("old", "opencode", "big-pickle", (100, 10, 0, 50, 0))
    self.v2_msg("old", "user")
    self.v2_msg("old", "assistant", "opencode", "big-pickle", tokens(100, 10, 0, 50))
    stats = self.scan()
    self.assertEqual(stats["modelUsage"]["big-pickle"],
                     {"inputTokens": 100, "outputTokens": 10, "cacheReadInputTokens": 50, "cacheCreationInputTokens": 0})
    self.assertEqual(stats["totalPrompts"], 1)
    self.assertEqual(stats["totalSessions"], 1)

  def test_session_totals_beyond_the_turns_count_on_the_session_model(self):
    # The title request leaves no message row but is in the session totals.
    self.v2_session("s", "opencode", "glm-5.3-flash-free", (1100, 15, 600, 384, 0))
    self.v2_msg("s", "assistant", "opencode", "glm-5.3-flash-free", tokens(1000, 10, 500))
    stats = self.scan()
    self.assertEqual(stats["modelUsage"]["glm-5.3-flash-free"],
                     {"inputTokens": 1100, "outputTokens": 615, "cacheReadInputTokens": 384, "cacheCreationInputTokens": 0})
    self.assertEqual(stats["todayTotalTokens"], 1100 + 615 + 384)

  def test_a_v1_only_session_still_counts(self):
    self.v1("legacy", "assistant", "opencode", "nemotron-3-ultra-free", tokens(8, 2))
    stats = self.scan()
    self.assertEqual(stats["modelUsage"]["nemotron-3-ultra-free"]["inputTokens"], 8)

  def test_native_providers_are_left_to_their_tabs_unless_they_cannot_see_the_session(self):
    self.v1("v1-claude", "assistant", "anthropic", "claude-sonnet-5-5", tokens(5, 5))
    self.v2_session("v2-claude", "anthropic", "claude-sonnet-5-5", (7, 3, 0, 0, 0))
    self.v2_msg("v2-claude", "assistant", "anthropic", "claude-sonnet-5-5", tokens(7, 3))
    self.v2_session("v2-fw", "fireworks-ai", "kimi", (9, 1, 0, 0, 0))
    self.v2_msg("v2-fw", "assistant", "fireworks-ai", "kimi", tokens(9, 1))
    stats = self.scan()
    # 1.x row: the native claude collector counts it. 2.x: nobody else does.
    self.assertEqual(stats["modelUsage"], {"claude-sonnet-5-5 · anthropic": {
      "inputTokens": 7, "outputTokens": 3, "cacheReadInputTokens": 0, "cacheCreationInputTokens": 0}})

  def test_once_the_natives_read_v2_this_tab_stops_counting_their_providers(self):
    (self.omarchy / "bin" / "omarchy-agent-usage-claude").write_text("FROM session_message\n")
    self.v2_session("v2-claude", "anthropic", "claude-sonnet-5-5", (7, 3, 0, 0, 0))
    self.v2_msg("v2-claude", "assistant", "anthropic", "claude-sonnet-5-5", tokens(7, 3))
    self.assertEqual(self.scan()["modelUsage"], {})

  def test_recent_days_are_token_totals_by_local_day(self):
    yesterday = int((dt.datetime.now() - dt.timedelta(days=1)).timestamp() * 1000)
    self.v2_session("a", "opencode", "m", (10, 0, 0, 0, 0), at=yesterday)
    self.v2_msg("a", "assistant", "opencode", "m", tokens(10, 0), at=yesterday)
    self.v2_session("b", "opencode", "m", (20, 0, 0, 0, 0))
    self.v2_msg("b", "assistant", "opencode", "m", tokens(20, 0))
    days = self.scan()["recentDays"]
    self.assertEqual(len(days), 7)
    self.assertEqual([d["messageCount"] for d in days[-2:]], [10, 20])
    self.assertEqual(days[-1]["date"], dt.date.today().isoformat())


class CommandLineTest(unittest.TestCase):
  RECORD = {"agent": "opencode", "messageCount": 1}

  def run_main(self, *args):
    out = io.StringIO()
    with mock.patch.object(COLLECTOR, "build_record", return_value=self.RECORD), \
         mock.patch.object(COLLECTOR, "write_record") as write, \
         mock.patch.object(COLLECTOR.sys, "argv", ["omarchy-agent-usage-opencode", *args]), \
         contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
      try:
        code = COLLECTOR.main()
      except SystemExit as exit_:
        code = exit_.code
    return code, out.getvalue(), write

  def test_print_and_stdout_print_without_writing(self):
    for flag in ("--print", "--stdout"):
      code, out, write = self.run_main(flag)
      self.assertEqual(code, 0, flag)
      self.assertEqual(json.loads(out), self.RECORD, flag)
      write.assert_not_called()

  def test_without_flag_writes_the_record(self):
    code, out, write = self.run_main()
    self.assertEqual((code, out), (0, ""))
    write.assert_called_once_with(self.RECORD)

  def test_help_names_the_alias(self):
    code, out, write = self.run_main("--help")
    self.assertEqual(code, 0)
    self.assertIn("--stdout", out)
    write.assert_not_called()

  def test_unknown_flag_exits_2(self):
    code, _, write = self.run_main("--bogus")
    self.assertEqual(code, 2)
    write.assert_not_called()


if __name__ == "__main__":
  unittest.main()
