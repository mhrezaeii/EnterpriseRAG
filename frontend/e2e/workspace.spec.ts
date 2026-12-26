import { expect, test } from "@playwright/test";

async function registerOrganization(
  page: import("@playwright/test").Page,
  suffix: string,
) {
  const createWorkspaceButton = page.getByRole("button", { name: "Create a new organization" });
  if (await createWorkspaceButton.count() === 0) {
    await page.getByRole("button", { name: "Already registered? Sign in" }).click();
  }
  await page.getByRole("button", { name: "Create a new organization" }).click();
  await page.getByLabel("Email").fill(`e2e-${suffix}@example.test`);
  await page.getByLabel("Password").fill("e2e-strong-password-2026");
  await page.getByLabel("Your name").fill("E2E User");
  await page.getByLabel("Organization name").fill(`E2E Organization ${suffix}`);
  await page.getByLabel("Organization slug").fill(`e2e-org-${suffix}`);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Authenticated workspace")).toBeVisible();
}

test("register, ingest, search and isolate organization data", async ({ page }) => {
  const suffix = `${Date.now()}`;
  await page.goto("/");
  await registerOrganization(page, suffix);
  const sessionCookie = (await page.context().cookies()).find((cookie) => cookie.name === "enterprise_rag_session");
  expect(sessionCookie?.httpOnly).toBe(true);
  expect(await page.evaluate(() => document.cookie)).not.toContain("enterprise_rag_session");
  await page.reload();
  await expect(page.getByText("Authenticated workspace")).toBeVisible();

  await page.getByLabel("Collection name").fill("E2E Policies");
  await page.getByLabel("URL slug").fill(`e2e-policies-${suffix}`);
  await page.getByRole("button", { name: "Create collection" }).click();
  await expect(page.locator(".collection-list").getByText("E2E Policies")).toBeVisible();

  await page.locator('input[type="file"]').setInputFiles({
    name: "retention-policy.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("The retention period is 30 days for standard operational records."),
  });

  await expect.poll(
    async () => {
      const current = await page.locator(".job-status strong").textContent();
      if (current !== "completed") {
        await page.getByRole("button", { name: "Refresh status" }).click();
      }
      return page.locator(".job-status strong").textContent();
    },
    { timeout: 60_000, intervals: [1000, 2000, 3000] },
  ).toBe("completed");

  await page.getByLabel("Question").fill("What is the retention period?");
  await page.getByRole("button", { name: "Search evidence" }).click();
  await expect(page.getByText("The retention period is 30 days for standard operational records.")).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await registerOrganization(page, `second-${suffix}`);
  await expect(page.locator(".collection-list").getByText("E2E Policies")).toHaveCount(0);
  await expect(page.locator(".stat-card").filter({ hasText: "Collections" }).locator("strong")).toHaveText("0");
});
