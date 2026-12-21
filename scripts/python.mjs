import { existsSync } from "node:fs";
import { join } from "node:path";

/** The project's virtual environment Python. */
export function venvPython() {
  const path = process.platform === "win32" ? join(".venv", "Scripts", "python.exe") : join(".venv", "bin", "python");
  if (!existsSync(path)) {
    console.error(`No Python virtual environment at .venv. Create it first (see README, "Run locally").`);
    process.exit(1);
  }
  return path;
}
