"use client";

import { useEffect, useMemo, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { startRunAction, type StartRunResult } from "../../app/[locale]/dashboard/test-runner/actions";
import type { RunnerSnapshot } from "../../lib/test-runner";

type StatusTone = "idle" | "running" | "pass" | "fail";
type TestLayer = RunnerSnapshot["scenarios"][number]["layer"];

const POLL_INTERVAL_MS = 2000;

function layerBadgeClass(layer: TestLayer): string {
  if (layer === "benchmark") return "border-violet-200 bg-violet-50 text-violet-800";
  if (layer === "backend")   return "border-sky-200 bg-sky-50 text-sky-800";
  if (layer === "frontend")  return "border-orange-200 bg-orange-50 text-orange-800";
  return "border-line bg-surface text-ink-muted"; // e2e
}

function toneClass(status: StatusTone): string {
  if (status === "pass") return "border-emerald-200 bg-emerald-50 text-emerald-800";
  if (status === "fail") return "border-rose-200 bg-rose-50 text-rose-800";
  if (status === "running") return "border-amber-200 bg-amber-50 text-amber-800";
  return "border-line bg-canvas text-ink-muted";
}

function prettyMs(ms: number): string {
  if (!Number.isFinite(ms)) return "-";
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
}

/**
 * State is rendered on the server (page.tsx) and arrives as `snapshot`.
 * This island only starts runs (Server Action) and, while a run is active,
 * re-renders the server page with router.refresh(): no client-side fetch.
 */
export function TestRunnerClient({ snapshot }: { snapshot: RunnerSnapshot }) {
  const router = useRouter();
  const [actionError, setActionError] = useState<string | null>(null);
  const [selectedScenario, setSelectedScenario] = useState<string | null>(null);
  const [isStarting, startTransition] = useTransition();
  const isRunning = snapshot.activeRun?.status === "running";
  const busy = isRunning || isStarting;

  useEffect(() => {
    if (!isRunning) return;
    const id = setInterval(() => router.refresh(), POLL_INTERVAL_MS);
    return () => clearInterval(id);
  }, [isRunning, router]);

  function runScenarios(scenarioIds?: string[]) {
    setActionError(null);
    startTransition(async () => {
      // No result when the request never reaches the action (e.g. the middleware
      // redirects an expired session to /login): tell the user instead of doing nothing.
      const result: StartRunResult | undefined = await startRunAction(scenarioIds).catch(() => undefined);
      if (!result?.ok) {
        setActionError(result?.error ?? "Could not start the run: your session may have expired. Reload the page.");
        return;
      }
      router.refresh();
    });
  }

  const statusCounts = useMemo(() => {
    const counts = { pass: 0, fail: 0, running: 0, idle: 0 };
    for (const scenario of snapshot.scenarios) {
      const active = snapshot.activeRun?.results[scenario.id];
      const status: StatusTone = active?.status || scenario.latest?.status || "idle";
      counts[status] += 1;
    }
    return counts;
  }, [snapshot.scenarios, snapshot.activeRun]);

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-ink">Test Runner</h2>
          <p className="mt-1 text-sm text-ink-muted">
            Run backend, frontend, and E2E scenarios from one visual dashboard.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => runScenarios()}
            className="rounded-xl bg-ink px-4 py-2 text-sm font-semibold text-canvas disabled:cursor-not-allowed disabled:opacity-50"
          >
            Run all scenarios
          </button>
          <button
            type="button"
            disabled={!selectedScenario || busy}
            onClick={() => selectedScenario && runScenarios([selectedScenario])}
            className="rounded-xl border border-line bg-canvas px-4 py-2 text-sm font-semibold text-ink disabled:cursor-not-allowed disabled:opacity-50"
          >
            Run selected
          </button>
        </div>
      </div>

      {actionError ? (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700">
          {actionError}
        </p>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">PASS</p>
          <p className="mt-1 text-2xl font-bold text-emerald-900">{statusCounts.pass}</p>
        </div>
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-rose-700">FAIL</p>
          <p className="mt-1 text-2xl font-bold text-rose-900">{statusCounts.fail}</p>
        </div>
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-amber-700">RUNNING</p>
          <p className="mt-1 text-2xl font-bold text-amber-900">{statusCounts.running}</p>
        </div>
        <div className="rounded-xl border border-line bg-canvas px-4 py-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted">IDLE</p>
          <p className="mt-1 text-2xl font-bold text-ink">{statusCounts.idle}</p>
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-line bg-canvas shadow-sm">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line bg-surface text-xs font-semibold uppercase tracking-wide text-ink-muted">
            <tr>
              <th className="px-4 py-3">Scenario</th>
              <th className="px-4 py-3">Layer</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Duration</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {snapshot.scenarios.map((scenario) => {
              const activeResult = snapshot.activeRun?.results[scenario.id];
              const status: StatusTone = activeResult?.status || scenario.latest?.status || "idle";
              const elapsedMs = activeResult?.elapsedMs ?? scenario.latest?.elapsedMs ?? 0;
              const logs = activeResult || scenario.latest;
              const selected = selectedScenario === scenario.id;
              return (
                <tr key={scenario.id} className="border-b border-line/80 align-top">
                  <td className="px-4 py-3">
                    <label className="flex cursor-pointer items-start gap-2">
                      <input
                        type="radio"
                        name="selected-scenario"
                        checked={selected}
                        onChange={() => setSelectedScenario(scenario.id)}
                        className="mt-1"
                      />
                      <span>
                        <span className="block font-semibold text-ink">{scenario.title}</span>
                        <span className="mt-0.5 block text-xs text-ink-muted">{scenario.description}</span>
                        <span className="mt-1 block text-[11px] text-ink-muted/80">{scenario.tags.join(" · ")}</span>
                      </span>
                    </label>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full border px-2 py-1 text-xs font-semibold uppercase ${layerBadgeClass(scenario.layer)}`}>
                      {scenario.layer}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full border px-2 py-1 text-xs font-semibold uppercase ${toneClass(status)}`}>
                      {status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-ink-muted">{prettyMs(elapsedMs)}</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-col gap-2">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => runScenarios([scenario.id])}
                        className="rounded-lg border border-line bg-canvas px-3 py-1.5 text-xs font-semibold text-ink disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        Run
                      </button>
                      <details>
                        <summary className="cursor-pointer text-xs font-semibold text-ink-muted">View logs</summary>
                        <div className="mt-2 max-h-40 overflow-auto rounded-lg border border-line bg-slate-950 p-2 font-mono text-[11px] text-slate-100">
                          <p className="text-slate-300">stdout</p>
                          <pre className="whitespace-pre-wrap">{logs?.stdout || "-"}</pre>
                          <p className="mt-2 text-slate-300">stderr</p>
                          <pre className="whitespace-pre-wrap">{logs?.stderr || "-"}</pre>
                        </div>
                      </details>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
