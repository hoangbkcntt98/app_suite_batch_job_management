import { readdir, lstat } from "node:fs/promises";
import path from "node:path";
import { NextResponse } from "next/server";
import { hasBatchJobAccess, WORKSPACE_ROOT } from "../../lib/server";

export const runtime = "nodejs";

const JOBS_ROOT = path.join(WORKSPACE_ROOT, "jobs");
async function findJobEntrypoints(): Promise<string[]> {
  const entries = await readdir(JOBS_ROOT, { withFileTypes: true });
  const scripts: string[] = [];
  for (const dir of entries) {
    if (!dir.isDirectory() || dir.name.startsWith(".")) continue;
    const file = `${dir.name}.py`;
    const stat = await lstat(path.join(JOBS_ROOT, dir.name, file)).catch((error: NodeJS.ErrnoException) => {
      if (error.code !== "ENOENT") throw error;
    });
    if (stat?.isFile()) scripts.push(`jobs/${dir.name}/${file}`);
  }
  return scripts.sort();
}

export async function GET() {
  if (!(await hasBatchJobAccess())) {
    return NextResponse.json({ message: "Unauthorized." }, { status: 401 });
  }

  try {
    const scripts = await findJobEntrypoints();
    return NextResponse.json({ scripts });
  } catch {
    return NextResponse.json(
      { message: "Không đọc được danh sách Python file trong jobs/." },
      { status: 500 },
    );
  }
}
