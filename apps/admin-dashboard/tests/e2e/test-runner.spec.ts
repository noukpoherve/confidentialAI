import { test, expect } from "@playwright/test";

test.describe("dashboard test runner", () => {
  test.beforeEach(async ({ context, baseURL }) => {
    // The dashboard middleware only checks that the session cookie is present.
    await context.addCookies([{ name: "ca_token", value: "e2e-test-session", url: baseURL! }]);
  });

  test("renders server-side with visual controls and status indicators", async ({ page }) => {
    await page.goto("/en/dashboard/test-runner");
    // Data is rendered on the server: the table is present without a client-side fetch.
    await expect(page.getByRole("heading", { name: "Test Runner" })).toBeVisible();
    await expect(page.locator("tbody tr").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Run all scenarios" })).toBeVisible();
    await expect(page.getByText("PASS", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("FAIL", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("RUNNING", { exact: true }).first()).toBeVisible();
  });

  test("starts a single scenario run from row action", async ({ page }) => {
    test.setTimeout(300000);
    await page.goto("/en/dashboard/test-runner");
    const rowButton = page.locator("tbody tr").first().getByRole("button", { name: "Run" });
    await expect(rowButton).toBeEnabled({ timeout: 240000 });
    // Runner state is kept in server memory across tests, so assert on the Server Action
    // round-trip itself rather than on a status that may already be displayed.
    const actionResponse = page.waitForResponse(
      (res) => res.request().method() === "POST" && res.request().headers()["next-action"] !== undefined
    );
    await rowButton.click();
    expect((await actionResponse).ok()).toBe(true);
    // Polling refreshes the server snapshot until the run finishes and buttons re-enable.
    await expect(rowButton).toBeEnabled({ timeout: 240000 });
    await expect(page.locator("tbody tr").first().getByText(/^(pass|fail)$/)).toBeVisible();
    // Scoped to the runner: Next.js also renders a global role="alert" route announcer.
    await expect(page.locator("section").getByRole("alert")).toHaveCount(0);
  });
});
