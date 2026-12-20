import { chromium } from "playwright";
import { randomBytes, randomUUID } from "node:crypto";
import { spawnSync } from "node:child_process";
import { mkdir } from "node:fs/promises";
import assert from "node:assert/strict";
import path from "node:path";

const root = path.resolve("..");
const python = process.platform === "win32"
  ? path.join(root, ".venv", "Scripts", "python.exe")
  : path.join(root, ".venv", "bin", "python");
const base = process.env.FINSIGHT_WEB_URL || "http://localhost:5173";
const screenshots = path.join(root, "docs", "phase-13-screenshots");
const email = `phase13-admin-${randomUUID()}@example.com`;
const password = randomBytes(32).toString("base64url");

function database(code, input) {
  const result = spawnSync(python, ["-c", code], {
    cwd: path.join(root, "backend"), input: JSON.stringify(input), encoding: "utf8",
  });
  assert.equal(result.status, 0, "Test account database operation failed");
}

let browser;
try {
  database(`
import json, sys
from app.auth.service import register
from app.database.session import SessionLocal
from app.models.enums import UserRole
account = json.load(sys.stdin)
with SessionLocal() as db:
    register(db, account['email'], 'Admin QA', account['password'], UserRole.ADMIN)
`, { email, password });
  await mkdir(screenshots, { recursive: true });
  browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(base + "/login");
  await page.getByLabel("Email address").fill(email);
  await page.locator("#login-password").fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard");
  await page.goto(base + "/admin");
  await page.getByRole("heading", { name: "Admin Console" }).waitFor();
  await page.getByText("finsight-financial-v1", { exact: true }).waitFor();
  assert.ok(await page.getByText("Indexed chunks", { exact: true }).isVisible());
  for (const width of [375, 768, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.waitForTimeout(150);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await page.screenshot({ path: path.join(screenshots, `admin-${width}.png`), fullPage: true });
  }
  console.log("PASS actual authorized admin console at 375/768/1440px");

  // Simulate a backend connection interruption without stopping the shared server.
  await page.route("**/api/indexing/status", (route) => route.abort("connectionrefused"));
  await page.getByRole("button", { name: "Refresh status" }).click();
  await page.getByRole("alert").filter({ has: page.getByRole("button", { name: "Retry" }) }).waitFor();
  await page.screenshot({ path: path.join(screenshots, "admin-network-error.png"), fullPage: true });
  await page.unroute("**/api/indexing/status");
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await page.getByText("finsight-financial-v1", { exact: true }).waitFor();
  console.log("PASS browser connection failure and recovery on retry");
} finally {
  if (browser) await browser.close();
  // Disable and demote only the unique account created by this test.
  database(`
import json, sys
from sqlalchemy import select
from app.database.session import SessionLocal
from app.models import User
from app.models.enums import UserRole
email = json.load(sys.stdin)['email']
with SessionLocal() as db:
    user = db.scalar(select(User).where(User.email == email))
    if user:
        user.is_active = False
        user.role = UserRole.USER
        db.commit()
`, { email });
}
