import { expect, test } from "@playwright/test";

test("uploads and error recovery: unsupported file rejected and missing run shows error state", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: /Enter Demo/i }).click();
  await expect(page.getByText(/Guest: guest-/)).toBeVisible({ timeout: 10000 });

  await page.getByRole("link", { name: "Research Workspace", exact: true }).click();
  await page.getByPlaceholder(/Session title/i).fill("Upload Error Audit");
  await page
    .getByPlaceholder(/Enter research objective/i)
    .fill("Verify unsupported file rejection in browser.");
  await page.getByRole("button", { name: /Create Session/i }).click();
  await expect(
    page.getByRole("heading", { name: "Upload Error Audit" }),
  ).toBeVisible({ timeout: 10000 });

  // Upload unsupported HTML file
  await page.locator('input[type="file"]').setInputFiles({
    name: "bad.html",
    mimeType: "text/html",
    buffer: Buffer.from("<script>alert(1)</script>"),
  });
  await expect(page.getByText(/Unsupported|allowed|failed/i).first()).toBeVisible({
    timeout: 10000,
  });

  // Direct navigation to nonexistent run displays clear error state
  await page.goto("/research-runs/nonexistent-run-id");
  await expect(page.getByText("Research run not found.")).toBeVisible({
    timeout: 10000,
  });
  await expect(
    page.getByRole("link", { name: /Back to Research Workspace/i }),
  ).toBeVisible();
});

test("mobile viewport responsiveness: landing page renders cleanly without horizontal overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(
    page.getByText("From AI-generated answers to evidence-backed intelligence."),
  ).toBeVisible();
  const hasOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(hasOverflow).toBe(false);
});
