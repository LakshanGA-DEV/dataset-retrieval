import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const find = async (page: Page, title: string) => {
  await page.goto("/");
  await page.getByLabel("Research or project title").fill(title);
  await page.keyboard.press("Enter");
  await expect(page.getByText(`Top matches for “${title}”`)).toBeVisible({ timeout: 20_000 });
  await expect(page.locator(".see-all")).toBeVisible();
};
const accessible = async (page: Page, name: string) => {
  await page.waitForTimeout(500); // entry animations change opacity while they run
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${name}: ${v.id} ${v.nodes.slice(0, 3).map((n) => n.target).join(" | ")}`)).toEqual([]);
};

test("search, understand the scores, refine, save, compare and export", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));

  await find(page, "House Price Prediction");
  await expect(page.getByRole("note")).toHaveText("Demonstration data, not live results");
  await expect(page.locator(".panel--insights")).toContainText("8 of 8 sources answered");
  await expect(page.locator(".card").first()).toContainText("Suitability");
  await accessible(page, "discover");

  // refine without starting over
  await page.getByRole("button", { name: "Refine" }).click();
  await page.getByLabel("Place").fill("India");
  await page.getByLabel("Smallest useful number of records").fill("500000");
  await accessible(page, "refine dialog");
  await page.getByRole("button", { name: "Search again" }).click();
  await expect(page.locator(".panel", { hasText: "Research gaps" })).toContainText("No match mentions India", { timeout: 20_000 });

  // all results: filter, sort, pick
  await page.locator(".see-all").click();
  await expect(page.getByRole("heading", { level: 1, name: "House Price Prediction" })).toBeVisible();
  await page.locator(".side__filters").getByLabel("Source").selectOption({ label: "Kaggle" });
  await expect(page.getByText(/^3 of \d+ results$/)).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await page.getByRole("button", { name: /Sort by/ }).click();
  await page.getByRole("button", { name: "Most records" }).click();
  await expect(page.locator(".card h3").first()).toContainText("House prices by block group");
  await accessible(page, "results");
  await page.getByRole("checkbox", { name: /^Compare/ }).nth(0).check();
  await page.getByRole("checkbox", { name: /^Compare/ }).nth(1).check();

  // save to a new collection
  await page.getByRole("button", { name: /^Save / }).first().click();
  await page.getByLabel("New collection name").fill("Thesis");
  await page.getByRole("button", { name: "Create and save" }).click();
  await expect(page.getByRole("checkbox", { name: "Thesis" })).toBeChecked();
  await page.keyboard.press("Escape");

  // compare and export
  await page.locator(".tray").getByRole("link", { name: "Compare" }).click();
  await expect(page.getByRole("rowheader", { name: "Overall suitability" })).toBeVisible();
  await accessible(page, "compare");
  const report = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export" }).click();
  expect((await report).suggestedFilename()).toBe("datafindr-comparison.md");

  // collections, history and explorer hold what was done
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Collections" }).click();
  await expect(page.getByRole("region", { name: "Thesis" }).locator(".card")).toHaveCount(1);
  await accessible(page, "collections");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "History" }).click();
  await expect(page.locator(".history li")).toHaveCount(2);
  await accessible(page, "history");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Explorer" }).click();
  await page.getByLabel("Search discovered datasets").fill("california");
  await expect(page.locator(".card").first()).toContainText("California");
  await accessible(page, "explorer");
  expect(problems).toEqual([]);
});

test("dataset page explains the score and the missing evidence", async ({ page }) => {
  await find(page, "Predicting Student Academic Performance");
  await page.locator(".card h3 a").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Student Performance");
  await expect(page.getByRole("img", { name: "Data quality: not known" })).toBeVisible();
  await page.getByText("How each score was calculated").click();
  await expect(page.getByRole("row", { name: /Data quality 15% Not scored/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Not inspected yet" })).toBeVisible();
  await accessible(page, "dataset");
  await page.getByRole("button", { name: /^Download/ }).first().click();
  await expect(page.getByRole("dialog")).toContainText("Check the terms on the source page");
  await accessible(page, "download dialog");
});

test("documents fill in the title", async ({ page }) => {
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Crop Yield in Tamil Nadu\nWe need district-wise data for 2010-2020.") });
  await expect(page.getByLabel("Research or project title")).toHaveValue("Crop Yield in Tamil Nadu");
  await expect(page.getByLabel(/Abstract or description/)).toHaveValue(/district-wise/);
  await page.locator('input[type="file"]').setInputFiles({ name: "x.exe", mimeType: "application/octet-stream", buffer: Buffer.from("MZ") });
  await expect(page.getByRole("alert")).toContainText("not supported");
});

test("bad input and empty results are explained", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Search for datasets" }).click();
  await expect(page.getByRole("alert")).toContainText("Enter a project title");
  await page.getByLabel("Research or project title").fill("Zzyzx Qwrtplk Vbnmdf");
  await page.keyboard.press("Enter");
  await expect(page.getByText("No matching dataset was found")).toBeVisible({ timeout: 20_000 });
  await expect(page.locator(".results")).toContainText("does not mean");
  await page.goto("/search/" + "0".repeat(32));
  await expect(page.getByText("This search does not exist")).toBeVisible();
  await page.goto("/nowhere");
  await expect(page.getByText("This page does not exist")).toBeVisible();
});

test("server problems are shown and can be retried", async ({ page }) => {
  await page.route("**/api/searches", (route) => route.fulfill({ status: 500, json: { detail: "Something went wrong on the server." } }));
  await page.goto("/");
  await page.getByRole("button", { name: "Disease Detection" }).click();
  await expect(page.getByRole("alert")).toContainText("Something went wrong on the server");
  await page.unroute("**/api/searches");
  await page.getByRole("button", { name: "Disease Detection" }).click();
  await expect(page.locator(".see-all")).toBeVisible({ timeout: 20_000 });
});

test("keyboard use: skip link, dialog focus and Escape", async ({ page }) => {
  await find(page, "Sentiment Analysis");
  await page.goto("/");
  await expect(page.locator(".card").first()).toBeVisible({ timeout: 20_000 });
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  const save = page.getByRole("button", { name: /^Save / }).first();
  await save.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(save).toBeFocused();
});

test("all data of a browser can be deleted", async ({ page }) => {
  await find(page, "Crop Yield Analysis");
  await page.getByRole("button", { name: "Your workspace" }).click();
  await page.getByRole("button", { name: "Delete all my data" }).click();
  await page.getByRole("button", { name: "Delete everything" }).click();
  await expect(page.getByText("Your data was deleted.")).toBeVisible();
  await expect(page.getByText("Start with a project title")).toBeVisible();
  await page.goto("/history");
  await expect(page.getByText("No searches yet")).toBeVisible();
});
