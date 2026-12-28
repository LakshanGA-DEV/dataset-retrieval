import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const find = async (page: Page, title: string) => {
  await page.goto("/");
  await page.getByLabel("Research or project title").fill(title);
  await page.keyboard.press("Enter");
  await expect(page.getByText(`Top matches for “${title}”`)).toBeVisible({ timeout: 20_000 });
  await expect(page.locator(".see-all")).toBeVisible();
};
const accessible = async (page: Page) => {
  await page.waitForTimeout(500);
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes.slice(0, 3).map((n) => n.target).join(" | ")}`)).toEqual([]);
};

test("priorities reorder the results and can be reset", async ({ page }) => {
  await find(page, "House Price Prediction");
  await page.locator(".see-all").click();
  const names = () => page.locator(".card h3").allInnerTexts();
  await expect(page.getByRole("heading", { level: 1, name: "House Price Prediction" })).toBeVisible();
  await expect(page.locator(".card--detailed h3").first()).toBeVisible();
  const before = await names();
  expect(before.length).toBeGreaterThan(5);
  await page.getByRole("button", { name: /^Priorities/ }).click();
  await accessible(page);
  await page.getByRole("button", { name: "Easy to reuse" }).click();
  for (const part of ["Project relevance", "Task compatibility", "Data type and columns"]) await page.getByRole("slider", { name: part }).fill("0");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByRole("button", { name: /Priorities.*changed by you/ })).toBeVisible();
  await expect.poll(names).not.toEqual(before);
  await page.reload();
  await expect(page.getByRole("button", { name: /Priorities.*changed by you/ })).toBeVisible();
  await page.getByRole("button", { name: /^Priorities/ }).click();
  await page.getByRole("button", { name: "Standard" }).click();
  await page.getByRole("button", { name: "Apply" }).click();
  await expect.poll(names).toEqual(before);
});

test("keywords can be corrected", async ({ page }) => {
  await find(page, "My final year project about farms");
  await page.getByRole("button", { name: "Refine" }).click();
  await page.getByLabel(/^Keywords to search for/).fill("x");
  await page.getByRole("button", { name: "Search again" }).click();
  await expect(page.getByRole("alert")).toContainText("2 to 60 characters");
  await page.getByLabel(/^Keywords to search for/).fill("crop yield, soil");
  await page.getByRole("button", { name: "Search again" }).click();
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(page.locator(".queries--panel")).toContainText("crop yield", { timeout: 20_000 });
});

test("a sample does not reuse an earlier description", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Add a project description" }).click();
  await page.getByLabel(/Abstract or description/).fill("Needs data from Kenya");
  const sent = page.waitForRequest((request) => request.method() === "POST" && request.url().endsWith("/api/searches"));
  await page.getByRole("button", { name: "Sentiment Analysis" }).click();
  expect((await sent).postDataJSON()).toEqual({ title: "Sentiment Analysis" });
});

test("a dataset can be loaded, cited and exported", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await find(page, "Heart transplant survival analysis");
  await page.getByRole("link", { name: "Transplant Survival Data", exact: true }).first().click();
  await expect(page.getByRole("heading", { name: "Load it in Python" })).toBeVisible();
  await page.getByRole("button", { name: "Copy the code" }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("from statsmodels.datasets import heart");
  await page.getByRole("button", { name: "pandas", exact: true }).click();
  await expect(page.locator(".code").last()).toContainText("pd.read_csv(url)");
  await accessible(page);
  const cited = page.waitForEvent("download");
  await page.getByRole("link", { name: "Cite (BibTeX)" }).click();
  expect((await cited).suggestedFilename()).toBe("datafindr-transplant-survival-data.bib");
  await page.getByRole("button", { name: /^Save/ }).first().click();
  await page.getByLabel("New collection name").fill("Survey");
  await page.getByRole("button", { name: "Create and save" }).click();
  await expect(page.getByRole("checkbox", { name: "Survey" })).toBeChecked();
  await page.goto("/collections");
  await page.getByRole("button", { name: "Export Survey" }).click();
  const list = page.waitForEvent("download");
  await page.getByRole("link", { name: "Citations (BibTeX)" }).click();
  expect((await list).suggestedFilename()).toBe("datafindr-survey.bib");
});

test("a new title can be searched while another search is running", async ({ page }) => {
  await page.goto("/");
  const title = page.getByLabel("Research or project title");
  let sent = 0;
  // Keeps the first search running for as long as the test needs it.
  await page.route(/\/api\/searches\/\w+$/, async (route) => {
    const response = await route.fetch();
    const search = await response.json() as { title: string };
    await route.fulfill({ response, json: search.title === "Disease Detection" ? { ...search, status: "running" } : search });
  });
  page.on("request", (request) => { if (request.method() === "POST" && request.url().endsWith("/api/searches")) sent += 1; });
  await title.fill("Disease Detection");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Searching for “Disease Detection”")).toBeVisible();
  await page.keyboard.press("Enter");
  await title.fill("Crop Yield Analysis");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Top matches for “Crop Yield Analysis”")).toBeVisible({ timeout: 20_000 });
  expect(sent).toBe(2);
});

test("a broken link explains itself and leads back", async ({ page }) => {
  for (const address of ["/dataset/cut-off", "/results/cut-off", "/nowhere"]) {
    await page.goto(address);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.locator("main")).not.toContainText("pattern");
  }
});
