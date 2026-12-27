import { expect, test } from "@playwright/test";

test("no page scrolls sideways and the main actions stay reachable", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "House Price Prediction" }).click();
  await expect(page.locator(".see-all")).toBeVisible({ timeout: 20_000 });
  const search = page.url();
  await page.locator(".see-all").click();
  await expect(page.locator(".card--detailed").first()).toBeVisible();
  const results = page.url();
  const dataset = await page.locator(".card h3 a").first().getAttribute("href");
  for (const url of [search, results, dataset!, "/explorer", "/check", "/collections", "/compare", "/history"]) {
    await page.goto(url);
    await page.waitForTimeout(400);
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    expect(content, url).toBeLessThanOrEqual(screen!);
  }
  if ((page.viewportSize()?.width ?? 0) < 760) {
    const bar = page.getByRole("navigation", { name: "Mobile" });
    await expect(bar).toBeVisible();
    for (const link of await bar.getByRole("link").all()) expect((await link.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    await bar.getByRole("link", { name: "Discover" }).click();
    await expect(page.locator(".card").first()).toBeVisible({ timeout: 20_000 });
  }
});
