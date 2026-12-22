import { expect, test } from "@playwright/test";

test("full real-backend browser E2E: guest onboarding, upload, 6-agent execution, graph, run manifest, report export, and logout", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByText("From AI-generated answers to evidence-backed intelligence."),
  ).toBeVisible();

  // Guest onboarding
  const enterDemoBtn = page.getByRole("button", { name: /Enter Demo/i });
  await enterDemoBtn.click();
  await expect(page.getByText(/Guest: guest-/)).toBeVisible({ timeout: 10000 });

  // Dashboard
  await page.getByRole("link", { name: "Dashboard", exact: true }).click();
  await expect(page.getByText("Workspace Dashboard")).toBeVisible();

  // Research Workspace -> Create session
  await page.getByRole("link", { name: "Research Workspace", exact: true }).click();
  await page
    .getByPlaceholder(/Session title/i)
    .fill("Playwright E2E Audit");
  await page
    .getByPlaceholder(/Enter research objective/i)
    .fill("Evaluate whether Low Emission Zones reduce urban PM2.5 and NO2.");
  await page.getByRole("button", { name: /Create Session/i }).click();
  await expect(
    page.getByRole("heading", { name: "Playwright E2E Audit" }),
  ).toBeVisible({
    timeout: 10000,
  });

  // Upload real sample document
  await page
    .locator('input[type="file"]')
    .setInputFiles("../samples/urban_air_pollution_brief.txt");
  await expect(
    page.getByText("urban_air_pollution_brief.txt").first(),
  ).toBeVisible({ timeout: 15000 });

  // Start 6-agent demo execution
  await page.getByRole("button", { name: /Run Research/i }).click();
  await expect(page.getByRole("link", { name: /Run #1/i })).toBeVisible({
    timeout: 30000,
  });

  // Inspect Evidence and Blackboard tabs
  await page.getByRole("button", { name: /^Evidence/i }).click();
  await page.getByRole("button", { name: /Irys Blackboard/i }).click();

  // Knowledge Graph page
  await page.getByRole("link", { name: "Knowledge Graph", exact: true }).click();
  await expect(page.getByText("Knowledge Graph Explorer")).toBeVisible();

  // Navigate back to Research Workspace and open Run #1 detail -> Generate Report
  await page
    .getByRole("navigation", { name: "Primary" })
    .getByRole("link", { name: "Research Workspace", exact: true })
    .click();
  await page
    .getByLabel("Select Research Session")
    .selectOption({ label: "Playwright E2E Audit (completed)" });
  await page.getByRole("link", { name: /Run #1/i }).click();
  await expect(page.getByText("Research Run #1")).toBeVisible({
    timeout: 10000,
  });
  await page.getByRole("button", { name: /Generate Report/i }).click();
  await expect(page.getByRole("link", { name: /Download/i }).first()).toBeVisible({
    timeout: 15000,
  });

  // Logout
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page.getByRole("button", { name: /Enter Demo/i })).toBeVisible({
    timeout: 10000,
  });
});
