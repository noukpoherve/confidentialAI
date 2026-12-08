import { test, expect } from "@playwright/test";

test.describe("dashboard test runner", () => {
  // The dashboard middleware only requires the session cookie to be present.
  test.beforeEach(async ({ context, baseURL }) => {
    await context.addCookies([{ name: "ca_token", value: "e2e", url: baseURL ?? "http://127.0.0.1:3000" }]);
  });

  test("renders visual controls and status indicators", async ({ page }) => {
    // State is server-rendered: the page arrives complete, no loading phase.
    await page.goto("/en/dashboard/test-runner");
    await expect(page.getByRole("heading", { name: "Test Runner" })).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole("button", { name: "Run all scenarios" })).toBeVisible();
    await expect(page.getByText("PASS")).toBeVisible();
    await expect(page.getByText("FAIL")).toBeVisible();
    await expect(page.getByText("RUNNING")).toBeVisible();
  });

  test("starts a single scenario run from row action", async ({ page }) => {
    test.setTimeout(300000);
    await page.goto("/en/dashboard/test-runner");
    const rowButton = page.locator("tbody tr").first().getByRole("button", { name: "Run" });
    await expect(rowButton).toBeVisible({ timeout: 30000 });
    await expect(rowButton).toBeEnabled({ timeout: 240000 });
    await rowButton.click();
    await expect(page.getByText("RUNNING")).toBeVisible();
  });

  test("refuses to start a run once the session cookie is gone", async ({ page, context }) => {
    await page.goto("/en/dashboard/test-runner");
    const rowButton = page.locator("tbody tr").first().getByRole("button", { name: "Run" });
    await expect(rowButton).toBeEnabled({ timeout: 240000 });
    // The Server Action is a public POST endpoint: it must check the session itself.
    await context.clearCookies();
    await rowButton.click();
    // Shown only when the action did not run: no run was started.
    await expect(page.getByText(/session may have expired/i)).toBeVisible();
  });
});
