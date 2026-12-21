// Starts the Python API (uvicorn, port 8000) and the Next.js UI (port 3000) together; Ctrl+C stops both.
// `node scripts/dev.mjs start` serves the production build instead of the dev server.
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { venvPython } from "./python.mjs";

const production = process.argv[2] === "start";
const apiPort = process.env.API_PORT ?? "8000";
const python = venvPython();
const envFile = existsSync(".env.local") ? ["--env-file", ".env.local"] : [];

const children = [
  spawn(python, ["-m", "uvicorn", "src.server.main:app", "--host", "127.0.0.1", "--port", apiPort, ...envFile], {
    stdio: "inherit",
  }),
  spawn(process.execPath, ["node_modules/next/dist/bin/next", production ? "start" : "dev", ...process.argv.slice(3)], {
    stdio: "inherit",
    env: { ...process.env, PYTHON_API_URL: `http://127.0.0.1:${apiPort}` },
  }),
];

let stopping = false;
function stop(code) {
  if (stopping) return;
  stopping = true;
  for (const child of children) if (child.exitCode === null) child.kill();
  process.exitCode = code;
}
for (const child of children) child.on("exit", (code) => stop(code ?? 1));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => stop(0));
