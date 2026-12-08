import { TestRunnerClient } from "../../../../components/dashboard/TestRunnerClient";
import { getRunnerSnapshot } from "../../../../lib/test-runner";

// Runner state lives in this server process's memory and changes while a run is
// in progress, so it must be read fresh on every request (never cached).
export const dynamic = "force-dynamic";

export default function DashboardTestRunnerPage() {
  return <TestRunnerClient snapshot={getRunnerSnapshot()} />;
}
