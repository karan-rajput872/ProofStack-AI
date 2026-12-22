import { expect, test } from "@playwright/test";

test("browser workspace isolation: Guest B cannot access Guest A session via direct URL", async ({
  browser,
}) => {
  const ctxA = await browser.newContext();
  const pageA = await ctxA.newPage();

  await pageA.goto("/");
  await pageA.getByRole("button", { name: /Enter Demo/i }).click();
  const badgeA = await pageA.getByText(/Guest: guest-/).textContent();

  await pageA.getByRole("link", { name: "Research Workspace", exact: true }).click();
  await pageA.getByPlaceholder(/Session title/i).fill("Guest A Private Session");
  await pageA
    .getByPlaceholder(/Enter research objective/i)
    .fill("Confidential isolation test objective for Guest A.");
  await pageA.getByRole("button", { name: /Create Session/i }).click();
  await expect(
    pageA.getByRole("heading", { name: "Guest A Private Session" }),
  ).toBeVisible({ timeout: 10000 });

  const sessionSelectVal = await pageA.locator("select").first().inputValue();
  await ctxA.close();

  const ctxB = await browser.newContext();
  const pageB = await ctxB.newPage();
  await pageB.goto("/");
  await pageB.getByRole("button", { name: /Enter Demo/i }).click();
  const badgeB = await pageB.getByText(/Guest: guest-/).textContent();
  expect(badgeB).not.toEqual(badgeA);

  // Guest B attempts direct navigation to Guest A's session ID
  await pageB.goto(`/research?sessionId=${sessionSelectVal}`);
  await expect(
    pageB.getByRole("heading", { name: "Guest A Private Session" }),
  ).toHaveCount(0);
  await ctxB.close();
});
