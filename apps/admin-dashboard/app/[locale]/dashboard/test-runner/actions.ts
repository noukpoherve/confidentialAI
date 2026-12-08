"use server";

import { cookies } from "next/headers";
import { startRun } from "../../../../lib/test-runner";

export type StartRunResult = { ok: true } | { ok: false; error: string };

const MAX_SCENARIO_IDS = 50;

function isScenarioIdList(value: unknown): value is string[] {
  return (
    Array.isArray(value) &&
    value.length <= MAX_SCENARIO_IDS &&
    value.every((id) => typeof id === "string" && id.length > 0 && id.length <= 100)
  );
}

/**
 * Starts a test run. Server Actions are reachable by direct POST, so the session
 * check and input validation must live here, not only in the dashboard middleware.
 */
export async function startTestRun(scenarioIds?: unknown): Promise<StartRunResult> {
  const cookieStore = await cookies();
  if (!cookieStore.get("ca_token")?.value) {
    return { ok: false, error: "Your session has expired. Please log in again." };
  }

  if (scenarioIds !== undefined && !isScenarioIdList(scenarioIds)) {
    return { ok: false, error: "Invalid scenario selection." };
  }

  // Unknown ids and concurrent runs are rejected by startRun itself.
  const result = startRun(scenarioIds);
  return result.ok ? { ok: true } : { ok: false, error: result.error };
}
