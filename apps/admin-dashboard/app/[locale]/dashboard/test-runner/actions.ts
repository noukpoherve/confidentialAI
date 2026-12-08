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
 * Start a run; no ids means every scenario. Server Actions are reachable by a
 * direct POST, so the session check and input validation live here, not only
 * in the dashboard middleware. Unknown ids and concurrent runs are rejected by
 * startRun itself.
 */
export async function startRunAction(scenarioIds?: unknown): Promise<StartRunResult> {
  const cookieStore = await cookies();
  if (!cookieStore.get("ca_token")?.value) {
    return { ok: false, error: "Your session has expired. Please log in again." };
  }
  if (scenarioIds !== undefined && !isScenarioIdList(scenarioIds)) {
    return { ok: false, error: "Invalid scenario selection." };
  }
  const result = startRun(scenarioIds);
  return result.ok ? { ok: true } : { ok: false, error: result.error };
}
