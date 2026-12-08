"use server";

import { startRun } from "../../../../lib/test-runner";

export type StartRunResult = { ok: true } | { ok: false; error: string };

/** Start a run; no ids means every scenario. Ids are checked against the catalogue by startRun. */
export async function startRunAction(scenarioIds?: unknown): Promise<StartRunResult> {
  if (
    scenarioIds !== undefined &&
    !(Array.isArray(scenarioIds) && scenarioIds.every((id) => typeof id === "string"))
  ) {
    return { ok: false, error: "Invalid scenario list." };
  }
  const result = startRun(scenarioIds as string[] | undefined);
  return result.ok ? { ok: true } : { ok: false, error: result.error };
}
