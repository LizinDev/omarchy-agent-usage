// Exercise the panel's JavaScript bindings without starting an Omarchy shell.
const assert = require("node:assert/strict")
const fs = require("node:fs")
const vm = require("node:vm")
const path = require("node:path")

const main = fs.readFileSync(path.join(__dirname, "../Main.qml"), "utf8")
const panel = fs.readFileSync(path.join(__dirname, "../Panel.qml"), "utf8")
function functions(source, names) {
  return names.map(name => source.match(new RegExp("  function " + name + "\\([^]*?\\n  }"))?.[0]).join("\n")
}
const ctx = vm.createContext({settings: {}, root: {}, agents: [], bundledProcess: {}, updateProcess: {}})
vm.runInContext(functions(main, ["balanceValue", "scheduleLimitsRetry", "updateCommand", "runBundled", "runUpdate", "runPackaged", "queuedIds", "queuedKind", "refreshSeconds"]), ctx)
vm.runInContext(functions(panel, ["windowSpanMs", "windowIsLong", "windowTitle", "limitWindow", "limitWindows"]), ctx)

const interval = main.match(/property int refreshIntervalSec: (.*)/)[1]
const checks = {
  interval() {
    for (const [input, expected] of [["abc", 900], [9999, 3600], [1, 30]]) {
      ctx.setting = () => input
      assert.equal(vm.runInContext(interval, ctx), expected)
    }
  },
  queue() {
    Object.assign(ctx.root, {bundledIds: ["copilot"], pendingBundledKind: "limits", pendingUpdateKind: "limits"})
    ctx.bundledProcess.running = ctx.updateProcess.running = true
    ctx.runUpdate("normal")
    assert.equal(ctx.root.pendingBundledKind, "normal")
    assert.equal(ctx.root.pendingUpdateKind, "normal")
    ctx.bundledProcess.running = false
    ctx.runBundled("limits", ["claude", "copilot"])
    assert.deepEqual(Array.from(ctx.bundledProcess.command.slice(-2)), ["--limits-only", "copilot"])
  },
  retry() {
    let starts = 0
    ctx.retryAgentIds = []
    ctx.agents = [{record: {id: "copilot", retryAdvised: true}}]
    ctx.providerEnabled = () => true
    ctx.limitsRetry = {restart() { starts++ }, stop() {}}
    ctx.scheduleLimitsRetry()
    ctx.scheduleLimitsRetry()
    assert.equal(starts, 1)
  },
  balance() { assert.equal(ctx.balanceValue({remaining: null}), null) },
  windows() {
    assert.equal(ctx.windowSpanMs("5 hours"), 18000000)
    assert.equal(ctx.windowSpanMs("Opus (1M context)"), 0)
    assert.equal(ctx.windowTitle("30-day"), "Monthly")
    assert.equal(ctx.limitWindows({limits: [{percent: false}]}).length, 0)
  },
  banner() {
    ctx.root.provider = {usageStatusText: "quota unavailable", authHelpText: ""}
    const expr = panel.match(/id: statusText[^]*?\n +text: (.*)/)[1]
    assert.equal(vm.runInContext(expr, ctx), "quota unavailable")
  },
  sections() {
    ctx.root.balance = {remaining: 1}
    ctx.root.limits = [{}]
    const expr = panel.match(/id: limitsSection\n +visible: (.*)/)[1]
    assert.equal(vm.runInContext(expr, ctx), false)
  },
  animation() {
    ctx.usage = {refreshing: true}
    ctx.root.opened = false
    assert.equal(vm.runInContext(panel.match(/\n +spinning: (.*)/)[1], ctx), false)
  }
}
for (const [name, check] of Object.entries(checks)) {
  try { check() } catch (e) { console.error(name, e.message); process.exitCode = 1 }
}
