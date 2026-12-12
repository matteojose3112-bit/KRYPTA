import { expect, test } from "@playwright/test";

test("new user can register, create a lead, and sign out", async ({ page }) => {
  const unique = Date.now();
  const email = `e2e-${unique}@example.com`;

  page.on("pageerror", error => console.error("Browser page error:", error.message));
  page.on("requestfailed", request => console.error("Browser request failed:", request.url(), request.failure()?.errorText));

  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Full name").fill("KRYPTA E2E User");
  await page.getByLabel("Workspace name").fill(`E2E Workspace ${unique}`);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill("E2E-Strong-Password-123");

  const registrationResponse = page.waitForResponse(response => response.url().endsWith("/api/v1/auth/register"));
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  const registered = await registrationResponse;
  const auth = await registered.json();
  expect(registered.status(), JSON.stringify(auth)).toBe(201);
  expect(auth.access_token).toBeTruthy();

  await expect(page.locator(".shell")).toBeVisible({ timeout: 15000 });
  const leadsNav = page.locator("nav .nav-link").filter({ hasText: "Leads" });
  await expect(leadsNav).toBeVisible();
  await leadsNav.click();
  await page.getByRole("button", { name: /Add lead/ }).click();
  await page.getByLabel("First name").fill("Taylor");
  await page.getByLabel("Last name").fill("Prospect");
  await page.getByLabel("Email", { exact: true }).fill(`lead-${unique}@example.com`);
  await page.getByRole("button", { name: "Create lead", exact: true }).click();

  await expect(page.getByText("Taylor Prospect")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Welcome back." })).toBeVisible();
});


test("workspace user can create a company and link a contact", async ({ page }) => {
  const unique = Date.now();
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Full name").fill("KRYPTA Directory User");
  await page.getByLabel("Workspace name").fill(`Directory Workspace ${unique}`);
  await page.getByLabel("Email address").fill(`directory-${unique}@example.com`);
  await page.getByLabel("Password").fill("Directory-Strong-Password-123");
  await page.getByRole("button", { name: "Create account", exact: true }).click();

  const directoryNav = page.locator("nav .nav-link").filter({ hasText: "Companies & contacts" });
  await expect(directoryNav).toBeVisible({ timeout: 15000 });
  await directoryNav.click();
  await page.getByRole("button", { name: /Add company/ }).click();
  const companyName = `Northstar E2E ${unique}`;
  await page.getByLabel("Company name").fill(companyName);
  await page.getByLabel("Website domain").fill(`northstar-${unique}.example.com`);
  await page.getByRole("button", { name: "Create record" }).click();
  await expect(page.getByText(companyName)).toBeVisible();

  await page.locator(".companies-tabs button").nth(1).click();
  await page.getByRole("button", { name: /Add contact/ }).click();
  await page.getByLabel("First name").fill("Morgan");
  await page.getByLabel("Last name").fill("Directory");
  await page.getByLabel("Email", { exact: true }).fill(`morgan-${unique}@example.com`);
  await expect(page.getByRole("heading", { name: "Create contact" })).toBeVisible();
  await page.locator("form.companies-form select").first().selectOption({ label: companyName });
  await page.getByRole("button", { name: "Create record" }).click();
  await expect(page.getByText("Morgan Directory")).toBeVisible();
  await expect(page.getByText(companyName)).toBeVisible();
});
