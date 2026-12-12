import * as https from "node:https";
import * as vscode from "vscode";
import {
  CONFIG_SECTION,
  type FormatOptions,
  MIN_CLI_VERSION,
  TOOL_NAME,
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
  runFormatter,
  runCommand,
  versionAtLeast,
} from "./format";
import {
  PYPI_JSON_URL,
  isNewerVersion,
  latestUvxArgs,
  parsePypiVersion,
  shouldCheckForUpdate,
  updateCommandFor,
} from "./update";

const output = vscode.window.createOutputChannel("SKILL Formatter");
const versionChecks = new Map<string, Promise<string | null>>();
const UPDATE_LAST_CHECK_KEY = "skfmt.updateCheck.last";
const UPDATE_LATEST_KEY = "skfmt.updateCheck.latest";
const UPDATE_NOTIFIED_KEY = "skfmt.updateCheck.notified";
const UPDATE_TIMEOUT_MS = 3000;

function showErrorWithOutput(message: string): void {
  const showOutput = "Show Output";
  void vscode.window.showErrorMessage(message, showOutput).then((choice) => {
    if (choice === showOutput) {
      output.show(true);
    }
  });
}

function commandKey(command: string, prefixArgs: string[]): string {
  return [command, ...prefixArgs].join("\0");
}

function cliVersion(
  command: string,
  prefixArgs: string[],
  timeoutMs: number,
): Promise<string | null> {
  const key = commandKey(command, prefixArgs);
  let pending = versionChecks.get(key);
  if (!pending) {
    pending = runCommand(command, [...prefixArgs, "--version"], "", timeoutMs)
      .then((result) => {
        const version = result.code === 0 ? parseVersion(result.stdout) : null;
        if (version === null) {
          versionChecks.delete(key);
        }
        return version;
      })
      .catch(() => {
        versionChecks.delete(key);
        return null;
      });
    versionChecks.set(key, pending);
  }
  return pending;
}

function probeCommand(
  command: string,
  _args: string[],
  timeoutMs: number,
): Promise<boolean> {
  return cliVersion(command, [], timeoutMs).then((version) => version !== null);
}

function forgetCliVersion(command: string, prefixArgs: string[]): void {
  versionChecks.delete(commandKey(command, []));
  versionChecks.delete(commandKey(command, prefixArgs));
}

function configFor(document?: vscode.TextDocument): FormatOptions {
  const config = vscode.workspace.getConfiguration(CONFIG_SECTION, document?.uri);
  const executable = config.get<string>("executablePath", "").trim();
  return {
    executable: executable || undefined,
    configPath: config.get<string>("configPath", "") || undefined,
    extraArgs: config.get<string[]>("extraArgs", []),
    stdinPath: document?.uri.scheme === "file" ? document.uri.fsPath : undefined,
    timeoutMs: config.get<number>("timeoutMs", 10000),
  };
}

function documentFilters(): vscode.DocumentFilter[] {
  const config = vscode.workspace.getConfiguration(CONFIG_SECTION);
  const languages = normalizeLanguages(config.get<string[]>("languages", ["skill"]));
  const extensions = normalizeExtensions(config.get<string[]>("extensions", []));
  const filters: vscode.DocumentFilter[] = [];
  for (const language of languages) {
    filters.push({ scheme: "file", language }, { scheme: "untitled", language });
  }
  for (const extension of extensions) {
    if (/^\.[A-Za-z0-9._+-]+$/.test(extension)) {
      filters.push({ scheme: "file", pattern: `**/*${extension}` });
    } else {
      filters.push({ scheme: "file" });
    }
  }
  return filters;
}

function documentEnabled(document: vscode.TextDocument): boolean {
  const config = vscode.workspace.getConfiguration(CONFIG_SECTION, document.uri);
  return matchesDocument(
    {
      languageId: document.languageId,
      scheme: document.uri.scheme,
      fsPath: document.uri.fsPath,
    },
    config.get<string[]>("languages", ["skill"]),
    config.get<string[]>("extensions", []),
  );
}

function fetchLatestVersion(timeoutMs: number): Promise<string | null> {
  return new Promise((resolve) => {
    const request = https.get(
      PYPI_JSON_URL,
      {
        headers: { "User-Agent": `${TOOL_NAME}-vscode` },
        timeout: timeoutMs,
      },
      (response) => {
        if (response.statusCode !== 200) {
          response.resume();
          resolve(null);
          return;
        }
        let body = "";
        response.setEncoding("utf8");
        response.on("data", (chunk: string) => {
          body += chunk;
        });
        response.on("end", () => {
          try {
            resolve(parsePypiVersion(JSON.parse(body)));
          } catch {
            resolve(null);
          }
        });
      },
    );
    request.on("timeout", () => {
      request.destroy();
      resolve(null);
    });
    request.on("error", () => resolve(null));
  });
}

async function checkCliUpdate(context: vscode.ExtensionContext): Promise<void> {
  const config = vscode.workspace.getConfiguration(CONFIG_SECTION);
  if (!config.get<boolean>("checkForUpdates", true)) {
    return;
  }
  const options = configFor();
  const resolved = await resolveCommand(options, (command, args) =>
    probeCommand(command, args, options.timeoutMs),
  );
  if (resolved === null) {
    return;
  }
  const version = await cliVersion(resolved.command, resolved.prefixArgs, options.timeoutMs);
  if (version === null) {
    return;
  }
  const now = Date.now();
  let latest = context.globalState.get<string>(UPDATE_LATEST_KEY, "");
  if (shouldCheckForUpdate(context.globalState.get<number>(UPDATE_LAST_CHECK_KEY, 0), now)) {
    const fetched = await fetchLatestVersion(UPDATE_TIMEOUT_MS);
    if (fetched !== null) {
      latest = fetched;
      await context.globalState.update(UPDATE_LATEST_KEY, latest);
    }
    await context.globalState.update(UPDATE_LAST_CHECK_KEY, now);
  }
  if (!latest || !isNewerVersion(latest, version)) {
    return;
  }
  if (resolved.source === "uvx" || resolved.source === "uv") {
    const args = latestUvxArgs(resolved.source);
    if (args !== null) {
      output.appendLine(`update check: refreshing ${resolved.source} to ${latest}`);
      const refreshed = await cliVersion(
        resolved.command,
        args,
        options.timeoutMs,
      );
      if (refreshed !== null) {
        versionChecks.delete(commandKey(resolved.command, resolved.prefixArgs));
        output.appendLine(`update check: refreshed to ${refreshed}`);
      }
    }
    return;
  }
  if (context.globalState.get<string>(UPDATE_NOTIFIED_KEY, "") === latest) {
    return;
  }
  await context.globalState.update(UPDATE_NOTIFIED_KEY, latest);
  const command = updateCommandFor(resolved.source);
  output.appendLine(`update check: installed ${version}, latest ${latest}; ${command}`);
  const copy = "Copy update command";
  const disable = "Disable update checks";
  const choice = await vscode.window.showInformationMessage(
    `${TOOL_NAME}: CLI ${version} is older than ${latest} on PyPI.`,
    copy,
    disable,
  );
  if (choice === copy) {
    await vscode.env.clipboard.writeText(command);
  } else if (choice === disable) {
    await config.update("checkForUpdates", false, vscode.ConfigurationTarget.Global);
  }
}

function lineRange(range: vscode.Range): string {
  let start = range.start.line + 1;
  let end = range.end.line + 1;
  if (range.end.character === 0 && range.end.line > range.start.line) {
    end -= 1;
  }
  if (end < start) {
    end = start;
  }
  return `${start}:${end}`;
}

function selectionBounds(
  document: vscode.TextDocument,
  range: vscode.Range,
): { start: number; end: number } {
  const endLine =
    range.end.character === 0 && range.end.line > range.start.line
      ? range.end.line - 1
      : range.end.line;
  const start = document.offsetAt(new vscode.Position(range.start.line, 0));
  const end =
    endLine + 1 < document.lineCount
      ? document.offsetAt(new vscode.Position(endLine + 1, 0))
      : document.getText().length;
  return { start, end };
}

async function formatDocument(
  document: vscode.TextDocument,
  range?: vscode.Range,
): Promise<vscode.TextEdit[]> {
  if (!documentEnabled(document)) {
    return [];
  }
  const options = configFor(document);
  const text = document.getText();
  const skipped = new Set<string>();
  let lastError: unknown = null;

  while (true) {
    const resolved = await resolveCommand(
      options,
      (command, args) => probeCommand(command, args, options.timeoutMs),
      skipped,
    );
    if (resolved === null) {
      if (lastError !== null) {
        output.appendLine(String(lastError));
        vscode.window.showErrorMessage(
          `${TOOL_NAME}: cannot run skfmt; install skfmt or ensure \`uvx skfmt\` works`,
        );
      } else {
        output.appendLine("skfmt is not installed and neither uvx nor uv is available");
        vscode.window.showErrorMessage(
          `${TOOL_NAME}: not found. Install skfmt, or install uv so the extension can run \`uvx skfmt\`.`,
        );
      }
      return [];
    }
    const command = describeCommand(resolved);
    const version = await cliVersion(resolved.command, resolved.prefixArgs, options.timeoutMs);
    if (version === null) {
      output.appendLine(`cannot determine version: ${command} --version`);
      const hint =
        resolved.source === "uvx" || resolved.source === "uv"
          ? "uvx/uv could not run skfmt; install skfmt locally or ensure PyPI is reachable"
          : "install or update the executable";
      vscode.window.showErrorMessage(
        `${TOOL_NAME}: cannot determine CLI version (${command}); ${hint}`,
      );
      return [];
    }
    if (!versionAtLeast(version, MIN_CLI_VERSION)) {
      output.appendLine(`${command} ${version} is older than required ${MIN_CLI_VERSION}`);
      vscode.window.showErrorMessage(
        `${TOOL_NAME} ${command} ${version} is too old; requires >= ${MIN_CLI_VERSION}. Run: uv tool install --force <repository>`,
      );
      return [];
    }
    const formatOptions: FormatOptions = { ...options };
    if (range) {
      formatOptions.lines = lineRange(range);
    }
    try {
      const result = await runFormatter(resolved, formatOptions, text);
      if (result.stderr) {
        output.appendLine(result.stderr.trimEnd());
      }
      if (result.code !== 0) {
        output.appendLine(
          `command: ${resolved.command} ${invocationArgs(resolved, formatOptions).join(" ")}`,
        );
        output.appendLine(`exit: ${result.code}`);
        showErrorWithOutput(formatFailureMessage(result.code, result.stderr));
        return [];
      }
      if (range) {
        const changed = changedSpan(text, result.stdout);
        const bounds = selectionBounds(document, range);
        if (changed && !containsSpan(bounds, changed)) {
          output.appendLine(
            `command: ${resolved.command} ${invocationArgs(resolved, formatOptions).join(" ")}`,
          );
          output.appendLine(
            `${TOOL_NAME} changed text outside lines ${formatOptions.lines}; edit refused`,
          );
          vscode.window.showErrorMessage(
            `${TOOL_NAME}: formatter changed text outside the selection; update the executable and retry`,
          );
          return [];
        }
      }
      const edit = minimalEdit(text, result.stdout);
      if (!edit) {
        return [];
      }
      return [
        vscode.TextEdit.replace(
          new vscode.Range(document.positionAt(edit.start), document.positionAt(edit.end)),
          edit.text,
        ),
      ];
    } catch (error) {
      if (resolved.source !== "configured" && isCommandUnavailableError(error)) {
        output.appendLine(`${command} is unavailable; trying the next command`);
        forgetCliVersion(resolved.command, resolved.prefixArgs);
        skipped.add(command);
        lastError = error;
        continue;
      }
      output.appendLine(String(error));
      showErrorWithOutput(`${TOOL_NAME}: cannot run ${command}: ${String(error)}`);
      return [];
    }
  }
}

export function activate(context: vscode.ExtensionContext): void {
  let providers: vscode.Disposable[] = [];

  const registerProviders = (): void => {
    for (const provider of providers) {
      provider.dispose();
    }
    providers = [];
    const documentSelector = documentFilters();
    if (documentSelector.length === 0) {
      return;
    }
    const config = vscode.workspace.getConfiguration(CONFIG_SECTION);
    const enableRange = config.get<boolean>("enableRangeFormatting", true);
    providers.push(
      vscode.languages.registerDocumentFormattingEditProvider(documentSelector, {
        provideDocumentFormattingEdits: (document) => formatDocument(document),
      }),
    );
    if (enableRange) {
      providers.push(
        vscode.languages.registerDocumentRangeFormattingEditProvider(documentSelector, {
          provideDocumentRangeFormattingEdits: (document, range) =>
            formatDocument(document, range),
        }),
      );
    }
  };

  registerProviders();

  context.subscriptions.push(
    { dispose: () => providers.forEach((provider) => provider.dispose()) },
    vscode.workspace.onDidChangeConfiguration((event) => {
      if (
        event.affectsConfiguration("skfmt.enableRangeFormatting") ||
        event.affectsConfiguration("skfmt.languages") ||
        event.affectsConfiguration("skfmt.extensions")
      ) {
        registerProviders();
      }
    }),
    vscode.commands.registerCommand(`${TOOL_NAME}.formatDocument`, async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        return;
      }
      if (!documentEnabled(editor.document)) {
        vscode.window.showInformationMessage(
          `${TOOL_NAME}: formatting is not enabled for language '${editor.document.languageId}' or this file extension; set ${CONFIG_SECTION}.languages or ${CONFIG_SECTION}.extensions`,
        );
        return;
      }
      const edits = await formatDocument(editor.document);
      if (edits.length) {
        await editor.edit((builder) => {
          for (const edit of edits) {
            builder.replace(edit.range, edit.newText);
          }
        });
      }
    }),
    vscode.commands.registerCommand(`${TOOL_NAME}.formatSelection`, async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        return;
      }
      if (!documentEnabled(editor.document)) {
        vscode.window.showInformationMessage(
          `${TOOL_NAME}: formatting is not enabled for language '${editor.document.languageId}' or this file extension; set ${CONFIG_SECTION}.languages or ${CONFIG_SECTION}.extensions`,
        );
        return;
      }
      const enabled = vscode.workspace
        .getConfiguration(CONFIG_SECTION, editor.document.uri)
        .get<boolean>("enableRangeFormatting", true);
      if (!enabled) {
        vscode.window.showInformationMessage(
          `${TOOL_NAME}: Format Selection is disabled by ${CONFIG_SECTION}.enableRangeFormatting`,
        );
        return;
      }
      const edits = await formatDocument(editor.document, editor.selection);
      if (edits.length) {
        await editor.edit((builder) => {
          for (const edit of edits) {
            builder.replace(edit.range, edit.newText);
          }
        });
      }
    }),
    output,
  );

  const updateTimer = setInterval(() => void checkCliUpdate(context), 60 * 60 * 1000);
  context.subscriptions.push({ dispose: () => clearInterval(updateTimer) });
  void checkCliUpdate(context);
}

export function deactivate(): void {}
