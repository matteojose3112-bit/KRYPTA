import { expect, test } from "@playwright/test";

test("new user can register, create a lead, and sign out", async ({ page }) => {
  const unique = Date.now();
  const email = `e2e-${unique}@example.test`;

  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Full name").fill("KRYPTA E2E User");
  await page.getByLabel("Workspace name").fill(`E2E Workspace ${unique}`);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill("E2E-Strong-Password-123");
  await page.getByRole("button", { name: "Create account", exact: true }).click();

  await expect(page.getByRole("button", { name: "Leads" })).toBeVisible();
  await page.getByRole("button", { name: "Leads" }).click();
  await page.getByRole("button", { name: /Add lead/ }).click();
  await page.getByLabel("First name").fill("Taylor");
  await page.getByLabel("Last name").fill("Prospect");
  await page.getByLabel("Email", { exact: true }).fill(`lead-${unique}@example.test`);
  await page.getByRole("button", { name: "Create lead", exact: true }).click();

  await expect(page.getByText("Taylor Prospect")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Welcome back." })).toBeVisible();
});
