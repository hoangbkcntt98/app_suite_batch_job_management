import { execFile } from "node:child_process";
import { promisify } from "node:util";
import path from "node:path";
import { NextRequest, NextResponse } from "next/server";
import { getJobExample } from "../../../lib/jobExamples";
import {
  hasBatchJobAccess,
  validateScriptPath,
  WORKSPACE_ROOT,
} from "../../../lib/server";

export const runtime = "nodejs";

const execFileAsync = promisify(execFile);
const MAX_USAGE_BYTES = 64 * 1024;

export async function POST(request: NextRequest) {
  if (!(await hasBatchJobAccess())) {
    return NextResponse.json({ message: "Unauthorized." }, { status: 401 });
  }

  const body = await request.json().catch(() => null);
  try {
    if (!body || typeof body !== "object") throw new Error("Invalid usage request.");
    const scriptPath = validateScriptPath(body.scriptPath);
    // Non-job modules (notably the scheduler) may ignore --help and start work.
    if (!getJobExample(scriptPath)) throw new Error("File này chưa đăng ký Usage.");
    const configuredPython = process.env.BATCH_JOB_PYTHON?.trim() ||
      "jobs/app-tools/.venv/bin/python";
    const python = path.isAbsolute(configuredPython)
      ? configuredPython
      : path.resolve(WORKSPACE_ROOT, configuredPython);
    const script = path.resolve(WORKSPACE_ROOT, scriptPath);
    const { stdout, stderr } = await execFileAsync(python, [script, "--help"], {
      cwd: WORKSPACE_ROOT,
      timeout: 10_000,
      maxBuffer: MAX_USAGE_BYTES,
      windowsHide: true,
    });
    const usage = [stdout, stderr].filter(Boolean).join("\n").trim();
    if (!usage) throw new Error("Script did not return usage output.");
    return NextResponse.json({ usage });
  } catch (error) {
    const commandError = error as Error & { stdout?: string; stderr?: string };
    const output = [commandError.stdout, commandError.stderr]
      .filter(Boolean)
      .join("\n")
      .trim();
    return NextResponse.json(
      {
        message: output || commandError.message || "Could not load script usage.",
      },
      { status: 400 },
    );
  }
}
