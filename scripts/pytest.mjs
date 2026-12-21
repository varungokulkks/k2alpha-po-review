// Runs the Python tests with the project's virtual environment.
import { spawnSync } from "node:child_process";
import { venvPython } from "./python.mjs";

const { status } = spawnSync(venvPython(), ["-m", "pytest", ...process.argv.slice(2)], { stdio: "inherit" });
process.exit(status ?? 1);
