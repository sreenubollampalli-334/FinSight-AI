import { chromium } from "playwright";
import { randomUUID, randomBytes } from "node:crypto";
import { mkdir } from "node:fs/promises";
import assert from "node:assert/strict";
import path from "node:path";

const base = process.env.FINSIGHT_WEB_URL || "http://localhost:5173";
const api = process.env.FINSIGHT_API_URL || "http://localhost:8000";
const screenshots = path.resolve("..", "docs", "phase-11-screenshots");
await mkdir(screenshots, { recursive: true });
const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--no-first-run"],
});
const errors = [];
let phase = "start";
const password = randomBytes(24).toString("base64url");
async function account(page, name) {
  const email = "phase11-" + randomUUID() + "@example.com";
  await page.goto(base + "/register");
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email address").fill(email);
  await page.locator("input[autocomplete=new-password]").first().fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await page.waitForURL("**/login");
  await page.getByRole("heading", { name: "Welcome back" }).waitFor();
  await page.getByLabel("Email address").fill(email);
  await page.locator("#login-password").fill(password);
  const response = page.waitForResponse(
    (r) =>
      r.url().endsWith("/api/auth/login") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  const login = await response;
  assert.equal(login.status(), 200);
  const { access_token } = await login.json();
  await page.waitForURL("**/dashboard");
  await page
    .getByRole("heading", { name: "Welcome, " + name.split(" ")[0] })
    .waitFor();
  return access_token;
}
try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
  });
  const page = await context.newPage();
  page.on("pageerror", (error) => errors.push(error.name));
  page.on("console", (message) => {
    if (
      message.type() === "error" &&
      !message.text().includes("Failed to load resource")
    )
      errors.push("console error");
  });
  await page.goto(base);
  await page.getByRole("heading", { name: /Financial intelligence/ }).waitFor();
  await page.screenshot({
    path: path.join(screenshots, "landing.png"),
    fullPage: true,
  });
  phase = "unauthenticated protection";
  await page.goto(base + "/history");
  await page.waitForURL("**/login");
  phase = "registration and login";
  await account(page, "Research Tester");
  const refresh = page.waitForResponse((r) =>
    r.url().endsWith("/api/auth/refresh"),
  );
  await page.reload();
  assert.equal((await refresh).status(), 200);
  await page.getByRole("heading", { name: "Welcome, Research" }).waitFor();
  await page.getByText("Apple revenue trend", { exact: true }).waitFor();
  await page.waitForFunction(
    () => document.querySelector(".chart svg") !== null,
    { timeout: 30000 },
  );
  await page.screenshot({
    path: path.join(screenshots, "dashboard.png"),
    fullPage: true,
  });
  console.log(
    "PASS auth, protected routes, real session restoration and dashboard",
  );
  phase = "responsive";
  for (const width of [375, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.waitForTimeout(300);
    const dimensions = await page.evaluate(() => ({
      viewport: innerWidth,
      document: document.documentElement.scrollWidth,
    }));
    assert(
      dimensions.document <= dimensions.viewport + 1,
      JSON.stringify(dimensions),
    );
    if (width === 375) {
      const menu = page.getByRole("button", { name: "Open navigation" });
      await menu.focus();
      await page.keyboard.press("Enter");
      await page.getByRole("navigation", { name: "Main navigation" }).waitFor();
      assert.equal(await menu.getAttribute("aria-expanded"), "true");
      await page.keyboard.press("Escape");
      assert.equal(await menu.getAttribute("aria-expanded"), "false");
    }
    if (width !== 1440)
      await page.screenshot({
        path: path.join(screenshots, "dashboard-" + width + ".png"),
        fullPage: true,
      });
  }
  await page.getByRole("button", { name: "Switch to light theme" }).click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
  await page.screenshot({
    path: path.join(screenshots, "dashboard-light.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  console.log("PASS 375/768/1440 viewport overflow and theme toggle");
  phase = "financial research";
  await page.goto(base + "/research");
  await page
    .getByRole("button", { name: "New conversation", exact: true })
    .click();
  await page.waitForURL("**/research/*");
  const conversation = page.url().split("/").at(-1);
  const query = page.getByRole("textbox", { name: "Research question" });
  await query.fill("What was Apple's revenue in fiscal year 2026?");
  const response1 = page.waitForResponse(
    (r) => r.url().endsWith("/api/research") && r.request().method() === "POST",
  );
  const ssePromise = page.waitForResponse(
    (r) => r.url().includes("/stream") && r.status() === 200,
  );
  await page.getByRole("button", { name: "Submit research" }).click();
  const submitted = await response1;
  assert.equal(submitted.status(), 202);
  const first = await submitted.json();
  const firstReportResponse = page.waitForResponse(
    (r) =>
      r.url().endsWith("/api/reports/" + first.research_id) &&
      r.status() === 200,
    { timeout: 90000 },
  );
  await ssePromise;
  await page
    .getByRole("heading", { name: /Executive summary/ })
    .waitFor({ timeout: 90000 });
  await page.getByRole("heading", { name: /Source citations/ }).waitFor();
  assert((await page.locator(".source-card").count()) > 0);
  const firstReport = await (await firstReportResponse).json();
  assert.equal(firstReport.execution_statistics.model_call_count, 0);
  assert.equal(firstReport.status, "completed");
  await page.locator(".agent-supervisor,.agent-completed").first().waitFor();
  await page.screenshot({
    path: path.join(screenshots, "research-report.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 375, height: 900 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
  );
  await page.screenshot({
    path: path.join(screenshots, "research-mobile.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  console.log(
    "PASS research queued, authenticated SSE, report, timeline and citations",
  );
  phase = "follow up";
  await query.fill("What about its net profit margin?");
  const response2 = page.waitForResponse(
    (r) => r.url().endsWith("/api/research") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Submit research" }).click();
  const secondResponse = await response2;
  assert.equal(secondResponse.status(), 202);
  const second = await secondResponse.json();
  assert.equal(second.conversation_id, conversation);
  const reportResponse = await page.waitForResponse(
    (r) =>
      r.url().endsWith("/api/reports/" + second.research_id) &&
      r.status() === 200,
    { timeout: 90000 },
  );
  const report = await reportResponse.json();
  assert.equal(report.status, "completed");
  assert.equal(report.execution_statistics.model_call_count, 0);
  assert.deepEqual(report.companies, ["AAPL"]);
  assert(
    report.verified_claims.some(
      (c) => c.metric === "net_profit_margin" && c.fiscal_year === 2026,
    ),
  );
  await page
    .getByRole("heading", {
      name: "What about its net profit margin?",
      exact: true,
    })
    .first()
    .waitFor();
  console.log("PASS follow-up resolved original company and fiscal year");
  phase = "comparison";
  await page.goto(base + "/compare");
  await page.getByRole("button", { name: "Compare companies" }).click();
  const comparison = await page.waitForResponse(
    (r) => r.url().endsWith("/api/financial/compare") && r.status() === 200,
    { timeout: 90000 },
  );
  const comparisonData = await comparison.json();
  assert(
    comparisonData.comparisons.some(
      (c) => c.first.value !== null && c.second.value !== null,
    ),
  );
  await page
    .getByRole("heading", { name: "Financial comparison and sources" })
    .waitFor();
  assert((await page.locator(".recharts-wrapper").count()) > 0);
  await page.screenshot({
    path: path.join(screenshots, "comparison.png"),
    fullPage: true,
  });
  console.log("PASS real company comparison and charts");
  await page.setViewportSize({ width: 768, height: 900 });
  await page.waitForTimeout(500);
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
    await page.evaluate(() =>
      JSON.stringify({
        viewport: innerWidth,
        pageWidth: document.documentElement.scrollWidth,
        overflowing: [...document.querySelectorAll("body *")]
          .filter(
            (e) =>
              e.getBoundingClientRect().right > innerWidth + 5 &&
              !e.closest(".table-scroll"),
          )
          .slice(0, 8)
          .map((e) => e.className),
      }),
    ),
  );
  await page.setViewportSize({ width: 1440, height: 1000 });
  phase = "company details";
  await page.goto(base + "/companies/AAPL");
  await page.getByRole("heading", { name: "Financial overview" }).waitFor();
  await page
    .getByRole("heading", { name: "Net profit margin trend" })
    .waitFor();
  await page.waitForFunction(() =>
    document.querySelector(".metric-card strong")?.textContent?.includes("$"),
  );
  await page.screenshot({
    path: path.join(screenshots, "company-details.png"),
    fullPage: true,
  });
  phase = "history and saved report";
  await page.goto(base + "/history");
  await page
    .getByText("What about its net profit margin?", { exact: true })
    .waitFor();
  const row = page
    .getByRole("row")
    .filter({ hasText: "What about its net profit margin?" });
  await row.getByRole("button", { name: "Save report" }).click();
  await row.getByRole("button", { name: "Saved", exact: true }).waitFor();
  await page.goto(base + "/saved-reports");
  await page
    .getByRole("heading", {
      name: "What about its net profit margin?",
      exact: true,
    })
    .waitFor();
  await page.getByRole("link", { name: "Open report", exact: true }).click();
  await page.getByRole("heading", { name: "Rate this research" }).waitFor();
  await page.getByRole("button", { name: "5 stars" }).click();
  await page
    .getByText("Comment (optional)")
    .locator("textarea")
    .fill("Verified in Phase 11 browser smoke.");
  await page.getByRole("button", { name: "Submit feedback" }).click();
  await page.getByRole("button", { name: "Update feedback" }).waitFor();
  console.log("PASS history, bookmark, saved reports and feedback");
  await page.goto(base + "/dashboard");
  await page.getByText("Recent research", { exact: true }).waitFor();
  await page
    .getByText("What about its net profit margin?", { exact: true })
    .waitFor();
  await page.screenshot({
    path: path.join(screenshots, "dashboard.png"),
    fullPage: true,
  });
  phase = "authorization";
  await page.goto(base + "/admin");
  await page.waitForURL("**/dashboard");
  const otherContext = await browser.newContext();
  const other = await otherContext.newPage();
  const otherToken = await account(other, "Other Tester");
  await other.goto(base + "/reports/" + first.research_id);
  await other
    .getByText("This resource is unavailable.", { exact: true })
    .waitFor();
  const forbidden = await other.request.get(api + "/api/indexing/status", {
    headers: { Authorization: "Bearer " + otherToken },
  });
  assert.equal(forbidden.status(), 403);
  await otherContext.close();
  console.log("PASS admin protection and two-user report isolation");
  phase = "logout";
  await page.goto(base + "/settings");
  await page.getByRole("button", { name: "Log out", exact: true }).click();
  await page.waitForURL("**/login");
  await page.goto(base + "/saved-reports");
  await page.waitForURL("**/login");
  assert.equal(
    await page
      .getByText("What about its net profit margin?", { exact: true })
      .count(),
    0,
  );
  assert.deepEqual(errors, []);
  console.log(
    "PASS logout, protected data dismissal, and no browser runtime exceptions",
  );
  await context.close();
} catch (error) {
  console.error(
    "FAILED at",
    phase,
    error instanceof Error ? error.message : "unknown",
  );
  throw error;
} finally {
  await browser.close();
}
