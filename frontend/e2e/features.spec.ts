import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

const accessible = async (page: Page) => {
  await page.waitForTimeout(500);
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes.slice(0, 3).map((n) => n.target).join(" | ")}`)).toEqual([]);
};
/** 200 passengers: "alive" repeats the answer, "deck" hides its gaps behind "?". */
const PASSENGERS = ["survived,alive,age,fare,deck", ...Array.from({ length: 200 }, (_, i) => {
  const survived = (i * 7) % 5 < 2 ? 1 : 0;
  return [survived, survived ? "yes" : "no", 18 + (i * 13) % 50, (7 + ((i * 31) % 90) + survived * 25).toFixed(2), i % 4 ? "?" : "ABC"[i % 3]].join(",");
})].join("\n");

test("only the chosen sources are searched", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".sources li").first()).toBeVisible();
  await page.keyboard.press("/");
  await expect(page.getByLabel("Research or project title")).toBeFocused();
  await page.keyboard.type("Income/wage prediction");
  await expect(page.getByLabel("Research or project title")).toHaveValue("Income/wage prediction");
  await page.getByRole("button", { name: /choose sources/ }).click();
  const boxes = page.getByRole("group", { name: "Sources to search" }).getByRole("checkbox");
  for (const box of await boxes.all()) if (await box.isEnabled()) await box.uncheck();
  await accessible(page);
  await page.getByRole("button", { name: "Search for datasets" }).click();
  await expect(page.getByRole("alert")).toContainText("Choose at least one source");
  await page.getByRole("checkbox", { name: "Open Library Catalogs" }).check();
  const sent = page.waitForRequest((request) => request.method() === "POST" && request.url().endsWith("/api/searches"));
  await page.getByRole("button", { name: "Search for datasets" }).click();
  expect((await sent).postDataJSON()).toEqual({ title: "Income/wage prediction", providers: ["library"] });
  await expect(page.locator(".panel--insights")).toContainText("1 of 1 sources answered", { timeout: 20_000 });
  await expect(page.locator(".card h3").first()).toContainText("Adult census income");

  // the starter notebook and similar datasets
  await page.locator(".card h3 a").first().click();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Starter notebook" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/\.ipynb$/);
  const notebook = JSON.parse(readFileSync(await file.path(), "utf8")) as { nbformat: number; cells: { source: string[] }[] };
  expect(notebook.nbformat).toBe(4);
  expect(notebook.cells.flatMap((cell) => cell.source).join("")).toContain("train_test_split");
});

test("similar datasets lead to each other", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Disease Detection" }).click();
  await expect(page.locator(".see-all")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("link", { name: "Heart disease (Cleveland)", exact: true }).first().click();
  const panel = page.getByRole("region", { name: "Similar datasets" });
  const other = panel.getByRole("link").first();
  const name = await other.innerText();
  await other.click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
});

test("your own file is checked for gaps, leaks and repeats", async ({ page }) => {
  await page.goto("/explorer");
  await page.getByRole("link", { name: "Check your own file" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Check your own file" })).toBeVisible();
  await page.getByRole("button", { name: "Check this file" }).click();
  await expect(page.getByRole("alert")).toContainText("Choose a file first");
  await page.locator('input[type="file"]').setInputFiles({ name: "passengers.csv", mimeType: "text/csv", buffer: Buffer.from(PASSENGERS) });
  await page.getByLabel(/^Project title/).fill("Predict who survived the Titanic");
  await page.getByRole("button", { name: "Check this file" }).click();
  await expect(page.getByRole("heading", { name: "Relationships between columns" })).toBeVisible({ timeout: 20_000 });
  const relations = page.getByRole("region", { name: "Relationships between columns" });
  await relations.getByRole("combobox").selectOption("survived");
  await expect(relations.locator(".note--warn")).toContainText("alive");
  await expect(relations.getByRole("row", { name: /alive.*1\.00/ })).toBeVisible();
  await relations.getByText(/^All \d+ columns in one table/).click();
  await expect(relations.getByRole("region", { name: /all columns/ })).toBeVisible();
  await expect(page.locator(".column", { hasText: "deck" })).toContainText("“?” stands for a missing value in 150 rows");
  await expect(page.locator(".steps")).toContainText("Turn hidden gaps into missing values");
  await accessible(page);
  const saved = page.waitForEvent("download");
  await page.getByRole("button", { name: "Starter notebook" }).click();
  const own = await saved;
  expect(own.suggestedFilename()).toBe("passengers-starter.ipynb");
  expect(readFileSync(await own.path(), "utf8")).toContain("passengers.csv");

  await page.locator('input[type="file"]').setInputFiles({ name: "photo.png", mimeType: "image/png", buffer: Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]) });
  await page.getByRole("button", { name: "Check this file" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Relationships between columns" })).toBeHidden();
});
