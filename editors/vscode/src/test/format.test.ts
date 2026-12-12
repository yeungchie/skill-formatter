import assert from "node:assert/strict";
import { test } from "node:test";

import {
  buildArgs,
  candidateCommands,
  changedSpan,
  containsSpan,
  describeCommand,
  formatFailureMessage,
  invocationArgs,
  isCommandUnavailableError,
  matchesDocument,
  minimalEdit,
  normalizeExtensions,
  normalizeLanguages,
  parseVersion,
  resolveCommand,
  runCommand,
  versionAtLeast,
} from "../format";
import {
  isNewerVersion,
  latestUvxArgs,
  parsePypiVersion,
  shouldCheckForUpdate,
  updateCommandFor,
} from "../update";

test("candidateCommands prefers local skfmt, then uvx, then uv", () => {
  assert.deepEqual(candidateCommands(), [
    { command: "skfmt", prefixArgs: [], source: "local" },
    { command: "uvx", prefixArgs: ["skfmt"], source: "uvx" },
    { command: "uv", prefixArgs: ["tool", "run", "skfmt"], source: "uv" },
  ]);
});

test("candidateCommands honors an explicit executable", () => {
  assert.deepEqual(candidateCommands("/opt/skfmt"), [
    { command: "/opt/skfmt", prefixArgs: [], source: "configured" },
  ]);
});

test("invocationArgs adds the uvx prefix", () => {
  assert.deepEqual(
    invocationArgs(
      { command: "uvx", prefixArgs: ["skfmt"], source: "uvx" },
      { extraArgs: [], stdinPath: "a.il", lines: "2:3", timeoutMs: 1000 },
    ),
    ["skfmt", "format", "--stdin-path", "a.il", "--lines", "2:3"],
  );
});

test("resolveCommand prefers a configured executable", async () => {
  let probed = false;
  const resolved = await resolveCommand(
    { executable: "/opt/skfmt", extraArgs: [], timeoutMs: 1000 },
    async () => {
      probed = true;
      return false;
    },
  );
  assert.deepEqual(resolved, {
    command: "/opt/skfmt",
    prefixArgs: [],
    source: "configured",
  });
  assert.equal(probed, false);
});

test("resolveCommand prefers local skfmt", async () => {
  const order: string[] = [];
  const resolved = await resolveCommand(
    { extraArgs: [], timeoutMs: 1000 },
    async (command) => {
      order.push(command);
      return command === "skfmt";
    },
  );
  assert.deepEqual(resolved, { command: "skfmt", prefixArgs: [], source: "local" });
  assert.deepEqual(order, ["skfmt"]);
});

test("resolveCommand falls back to uvx then uv", async () => {
  const uvx = await resolveCommand(
    { extraArgs: [], timeoutMs: 1000 },
    async (command) => command === "uvx",
  );
  assert.deepEqual(uvx, { command: "uvx", prefixArgs: ["skfmt"], source: "uvx" });
  const uv = await resolveCommand(
    { extraArgs: [], timeoutMs: 1000 },
    async (command) => command === "uv",
  );
  assert.deepEqual(uv, {
    command: "uv",
    prefixArgs: ["tool", "run", "skfmt"],
    source: "uv",
  });
});

test("resolveCommand skips excluded candidates", async () => {
  const order: string[] = [];
  const resolved = await resolveCommand(
    { extraArgs: [], timeoutMs: 1000 },
    async (command) => {
      order.push(command);
      return true;
    },
    new Set(["skfmt"]),
  );
  assert.deepEqual(resolved, { command: "uvx", prefixArgs: ["skfmt"], source: "uvx" });
  assert.deepEqual(order, ["uvx"]);
});

test("resolveCommand returns null when nothing is available", async () => {
  assert.equal(
    await resolveCommand({ extraArgs: [], timeoutMs: 1000 }, async () => false),
    null,
  );
});

test("isCommandUnavailableError distinguishes missing executables from timeouts", () => {
  const missing = Object.assign(new Error("spawn skfmt ENOENT"), { code: "ENOENT" });
  assert.equal(isCommandUnavailableError(missing), true);
  assert.equal(isCommandUnavailableError(new Error("skfmt timed out after 1000 ms")), false);
  assert.equal(isCommandUnavailableError(new Error("formatting failed")), false);
});

test("runCommand classifies a missing executable as unavailable", async () => {
  await assert.rejects(
    runCommand(`skfmt-missing-${process.pid}-${Date.now()}`, [], "", 1000),
    (error: unknown) => isCommandUnavailableError(error),
  );
});

test("describeCommand joins the prefix args", () => {
  assert.equal(
    describeCommand({ command: "uvx", prefixArgs: ["skfmt"], source: "uvx" }),
    "uvx skfmt",
  );
});

test("formatFailureMessage includes the last error line", () => {
  assert.equal(
    formatFailureMessage(2, "warning\nstdin: internal verification failed: structure changed\n"),
    "skfmt: formatting failed: internal verification failed: structure changed; document left unchanged",
  );
});

test("formatFailureMessage falls back to the exit code", () => {
  assert.equal(
    formatFailureMessage(2, ""),
    "skfmt: formatting failed (exit 2); document left unchanged",
  );
});

test("formatFailureMessage truncates long details", () => {
  const message = formatFailureMessage(2, `stdin: ${"x".repeat(300)}`);
  assert.ok(message.length < 300);
  assert.ok(message.endsWith("…; document left unchanged"));
});

test("buildArgs includes config, stdin path and range", () => {
  assert.deepEqual(
    buildArgs({
      executable: "skfmt",
      configPath: "cfg.toml",
      extraArgs: ["--cats", "eol"],
      stdinPath: "a.il",
      lines: "3:5",
      timeoutMs: 1000,
    }),
    [
      "format",
      "--config",
      "cfg.toml",
      "--stdin-path",
      "a.il",
      "--lines",
      "3:5",
      "--cats",
      "eol",
    ],
  );
});

test("minimalEdit returns null when unchanged", () => {
  assert.equal(minimalEdit("a\n", "a\n"), null);
});

test("minimalEdit finds the changed span", () => {
  assert.deepEqual(minimalEdit("foo(a)\n", "foo( a )\n"), {
    start: 4,
    end: 5,
    text: " a ",
  });
});

test("changedSpan stays inside the selected lines", () => {
  const inside = changedSpan("foo( 1 )\nbar( 3 )\n", "foo(1)\nbar( 3 )\n");
  assert.ok(inside);
  assert.equal(containsSpan({ start: 0, end: 9 }, inside), true);
});

test("changedSpan detects edits outside the selected lines", () => {
  const outside = changedSpan("foo( 1 )\nbar( 3 )\n", "foo(1)\nbar(3)\n");
  assert.ok(outside);
  assert.equal(containsSpan({ start: 0, end: 9 }, outside), false);
});

test("parseVersion reads skfmt --version output", () => {
  assert.equal(parseVersion("skfmt 0.2.0\n"), "0.2.0");
  assert.equal(parseVersion("no version here"), null);
});

test("versionAtLeast compares numeric components", () => {
  assert.equal(versionAtLeast("0.2.0", "0.2.0"), true);
  assert.equal(versionAtLeast("0.1.9", "0.2.0"), false);
  assert.equal(versionAtLeast("0.10.0", "0.2.0"), true);
  assert.equal(versionAtLeast("1.0.0", "0.2.0"), true);
});

test("isNewerVersion compares PyPI and installed versions", () => {
  assert.equal(isNewerVersion("0.2.0", "0.1.0"), true);
  assert.equal(isNewerVersion("0.1.0", "0.2.0"), false);
  assert.equal(isNewerVersion("0.2.0", "0.2.0"), false);
  assert.equal(isNewerVersion("invalid", "0.2.0"), false);
});

test("parsePypiVersion reads the PyPI JSON version", () => {
  assert.equal(parsePypiVersion({ info: { version: "0.2.0" } }), "0.2.0");
  assert.equal(parsePypiVersion({ info: { version: 2 } }), null);
  assert.equal(parsePypiVersion(null), null);
});

test("shouldCheckForUpdate respects the daily interval", () => {
  const now = 10 * 24 * 60 * 60 * 1000;
  assert.equal(shouldCheckForUpdate(undefined, now), true);
  assert.equal(shouldCheckForUpdate(now - 1000, now), false);
  assert.equal(shouldCheckForUpdate(now - 24 * 60 * 60 * 1000, now), true);
});

test("updateCommandFor picks the matching upgrade command", () => {
  assert.equal(updateCommandFor("local"), "uv tool upgrade skfmt");
  assert.equal(updateCommandFor("configured"), "uv tool upgrade skfmt");
  assert.equal(updateCommandFor("uvx"), "uvx skfmt@latest --version");
  assert.equal(updateCommandFor("uv"), "uvx skfmt@latest --version");
});

test("latestUvxArgs refreshes only ephemeral uvx/uv commands", () => {
  assert.deepEqual(latestUvxArgs("uvx"), ["skfmt@latest"]);
  assert.deepEqual(latestUvxArgs("uv"), ["tool", "run", "skfmt@latest"]);
  assert.equal(latestUvxArgs("local"), null);
  assert.equal(latestUvxArgs("configured"), null);
});

test("normalizeLanguages trims, lowercases, and removes duplicates", () => {
  assert.deepEqual(normalizeLanguages([" SKILL ", "skill", "", "Other"]), ["skill", "other"]);
  assert.deepEqual(normalizeLanguages([]), []);
});

test("normalizeExtensions accepts dotless and starred forms", () => {
  assert.deepEqual(normalizeExtensions([".IL", "ils", "*.il", " .ils ", ".", ""]), [
    ".il",
    ".ils",
  ]);
  assert.deepEqual(normalizeExtensions([]), []);
});

test("matchesDocument selects by language id case-insensitively", () => {
  const document = { languageId: "SKILL", scheme: "untitled" };
  assert.equal(matchesDocument(document, ["skill"], []), true);
  assert.equal(matchesDocument(document, ["other"], []), false);
  assert.equal(matchesDocument({ languageId: "plaintext", scheme: "file" }, ["skill"], []), false);
});

test("matchesDocument selects file extensions only for file documents", () => {
  const file = { languageId: "plaintext", scheme: "file", fsPath: "C:/work/foo.ILS" };
  assert.equal(matchesDocument(file, ["skill"], ["ils"]), true);
  assert.equal(matchesDocument(file, ["skill"], [".il"]), false);
  assert.equal(
    matchesDocument({ languageId: "plaintext", scheme: "untitled" }, ["skill"], [".ils"]),
    false,
  );
});

test("runFormatter pipes stdin to stdout", async () => {
  const result = await runCommand(
    process.execPath,
    ["-e", "process.stdin.pipe(process.stdout)"],
    "hello\n",
    5000,
  );
  assert.equal(result.code, 0);
  assert.equal(result.stdout, "hello\n");
});
