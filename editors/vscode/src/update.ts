import { type CommandSource, TOOL_NAME, parseVersion } from "./format";

export const UPDATE_CHECK_INTERVAL_MS = 24 * 60 * 60 * 1000;
export const PYPI_JSON_URL = "https://pypi.org/pypi/skfmt/json";

export function isNewerVersion(candidate: string, current: string): boolean {
  const left = parseVersion(candidate);
  const right = parseVersion(current);
  if (!left || !right) {
    return false;
  }
  const leftParts = left.split(".").map(Number);
  const rightParts = right.split(".").map(Number);
  for (let index = 0; index < 3; index += 1) {
    if (leftParts[index] !== rightParts[index]) {
      return leftParts[index] > rightParts[index];
    }
  }
  return false;
}

export function shouldCheckForUpdate(
  lastCheck: number | undefined,
  now: number,
  intervalMs = UPDATE_CHECK_INTERVAL_MS,
): boolean {
  if (!lastCheck || lastCheck > now) {
    return true;
  }
  return now - lastCheck >= intervalMs;
}

export function parsePypiVersion(payload: unknown): string | null {
  if (typeof payload !== "object" || payload === null) {
    return null;
  }
  const info = (payload as { info?: { version?: unknown } }).info;
  if (!info || typeof info.version !== "string") {
    return null;
  }
  return parseVersion(info.version);
}

export function updateCommandFor(source: CommandSource): string {
  if (source === "uvx" || source === "uv") {
    return `uvx ${TOOL_NAME}@latest --version`;
  }
  return `uv tool upgrade ${TOOL_NAME}`;
}

export function latestUvxArgs(source: CommandSource): string[] | null {
  if (source === "uvx") {
    return [`${TOOL_NAME}@latest`];
  }
  if (source === "uv") {
    return ["tool", "run", `${TOOL_NAME}@latest`];
  }
  return null;
}
