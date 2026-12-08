import { NextResponse } from "next/server";
import { getRunnerMeta, getRunnerSnapshot } from "../../../../lib/test-runner";

export const runtime = "nodejs";

export async function GET() {
  try {
    return NextResponse.json({ ...getRunnerSnapshot(), meta: getRunnerMeta() });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Internal error";
    return NextResponse.json({ error: message, scenarios: [], activeRun: null }, { status: 500 });
  }
}
