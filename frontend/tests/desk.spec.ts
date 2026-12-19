import { test, expect } from "@playwright/test";

test("two rehearsals, old approval, duplicate receipt, responsive and offline", async ({
  page,
}) => {
  test.setTimeout(120000);
  const token = process.env.PRESENTER_TOKEN;
  if (!token) throw Error("Set PRESENTER_TOKEN to the local operator token");
  const url = process.env.TEST_URL || "http://127.0.0.1:8000";
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click({ timeout: 8000 });
  const login = async () => {
    await click("Presenter");
    await page.getByLabel("Operator token").fill(token);
    await click("Sign in");
  };
  const shot = async (name: string) => {
    for (const [width, height] of [
      [1366, 768],
      [1440, 900],
      [390, 844],
    ]) {
      await page.setViewportSize({ width, height });
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
      await page.screenshot({
        path: "test-results/" + name + width + ".png",
        fullPage: true,
      });
    }
  };
  await page.goto(url);
  await expect(
    page.locator(".strip").getByText(/Development fixture/),
  ).toBeVisible();
  for (const late of [false, true]) {
    await page.setViewportSize({ width: 1366, height: 768 });
    if (late) await click("Presenter");
    else await login();
    await click("Reset case");
    await click("1 · Rehearse customer turns");
    await click("2 · Load partner facts · 12:46");
    await click("3 · Compare offers");
    await expect(page.locator("dialog")).toContainText("Presented offer 1");
    await click("Close");
    await shot("offer");
    await click("Presenter");
    if (late) {
      await click("Add 10 min");
      await click("Submit previous choice · Without starter");
      await expect(page.locator("dialog")).toContainText(
        "Old approval rejected",
      );
      await expect(page.locator("main")).toContainText(
        "Waiting for a new decision",
      );
      await click("Close");
      await shot("delay");
      await click("Presenter");
      await click("Confirm · Cancel order");
    } else await click("Confirm · Without starter");
    await click("Repeat confirmation");
    await click("Close");
    await expect(page.locator("h1")).toContainText(late ? "₹480" : "₹180");
    await shot("receipt");
  }
  await page.route("**/api/case", (route) => route.abort());
  await expect(page.getByRole("alert")).toContainText("Handoff pending");
});
