import { TestRunnerClient } from "../../../../components/dashboard/TestRunnerClient";
import { getRunnerSnapshot } from "../../../../lib/test-runner";

// Runner state lives in this server process and changes on every run:
// render per request, never from cache.
export const dynamic = "force-dynamic";

export default function DashboardTestRunnerPage() {
  return <TestRunnerClient snapshot={getRunnerSnapshot()} />;
}
