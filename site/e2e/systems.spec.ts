import { test, expect } from "@playwright/test";

test.describe("Systems index page", () => {
  test("renders all known systems", async ({ page }) => {
    await page.goto("/systems/");
    await expect(page.locator("main h1")).toHaveText("Systems");

    // All system display names should appear. More entries may be added over
    // time, so assert presence rather than an exact row count.
    for (const name of ["OpenSPP", "openIMIS", "DCI", "FHIR R4", "DHIS2", "OpenCRVS"]) {
      await expect(page.getByText(name)).toBeVisible();
    }
  });

  test("each system links to its detail page", async ({ page }) => {
    await page.goto("/systems/");
    const opensppLink = page.locator('a[href="/systems/openspp/"]');
    await expect(opensppLink).toBeVisible();
  });

  test("shows review status badges", async ({ page }) => {
    await page.goto("/systems/");
    const badges = page.locator(".badge-unreviewed");
    await expect(badges.first()).toBeVisible();
  });
});

test.describe("System detail page", () => {
  test("OpenSPP page renders with correct content", async ({ page }) => {
    await page.goto("/systems/openspp/");

    // Header
    await expect(page.locator("main h1")).toContainText("OpenSPP");
    await expect(page.locator("main .badge-unreviewed")).toBeVisible();

    // Breadcrumb links back to systems index
    const breadcrumbLink = page.locator('.breadcrumb a[href="/systems/"]');
    await expect(breadcrumbLink).toBeVisible();

    // Description
    await expect(page.getByText("Open-source social protection platform")).toBeVisible();

    // Issue link
    const issueLink = page.locator('a[href*="issues/new"]');
    await expect(issueLink.first()).toBeVisible();
  });

  test("OpenSPP page shows vocabulary table with correct entries", async ({ page }) => {
    await page.goto("/systems/openspp/");

    // Should have a vocabularies table
    const table = page.locator("#vocabularies table");
    await expect(table).toBeVisible();

    const sexRow = page.locator("#vocabularies tr", { hasText: "sex" });
    await expect(sexRow).toBeVisible();
    await expect(sexRow.getByText("Value mapping")).toBeVisible();
    await expect(table.getByText("gender-type", { exact: true })).toHaveCount(0);

    // education-level should be listed (has both value mapping and same standard,
    // but shows as value mapping per plan)
    const educationRow = page.locator("#vocabularies tr", { hasText: "education-level" });
    await expect(educationRow).toBeVisible();
  });

  test("OpenSPP shared-standard rows show representations and unverified coverage", async ({ page }) => {
    await page.goto("/systems/openspp/");

    // country is same-standard only for openspp
    const countryRow = page.locator("#vocabularies tr", { hasText: "country" });
    await expect(countryRow).toBeVisible();
    await expect(countryRow.getByText("Shared standard")).toBeVisible();
    await expect(countryRow.getByText("Code-level coverage unverified")).toBeVisible();
    await expect(countryRow).toContainText("XA, XK and ZZ");
    const languageRow = page.locator("#vocabularies tr", { hasText: "language" });
    await expect(languageRow).toContainText("Set 3");
    await expect(languageRow).toContainText("Set 1");
    await expect(languageRow).toContainText("Code-level coverage unverified");
  });

  test("DHIS2 page has fewer vocabularies than OpenSPP", async ({ page }) => {
    await page.goto("/systems/dhis2/");
    await expect(page.locator("main h1")).toContainText("DHIS2");

    const rows = page.locator("#vocabularies table tbody tr");
    const count = await rows.count();
    // DHIS2 has 3 vocabularies
    expect(count).toBeLessThanOrEqual(5);
    expect(count).toBeGreaterThanOrEqual(3);
  });

  test("vocabulary links point to vocab pages", async ({ page }) => {
    await page.goto("/systems/openspp/");
    // Links include a #system hash fragment pointing at the relevant mapping
    // section, so match by prefix.
    const vocabLink = page.locator('a[href^="/vocab/sex"]');
    await expect(vocabLink.first()).toBeVisible();
  });

  test("report issue button appears at bottom", async ({ page }) => {
    await page.goto("/systems/openspp/");
    const buttons = page.locator('a.btn', { hasText: "Report an issue" });
    await expect(buttons).toBeVisible();
  });

  test("DHIS2 page shows concept matches section", async ({ page }) => {
    await page.goto("/systems/dhis2/");
    const heading = page.locator("h2", { hasText: "Concept matches" });
    await expect(heading).toBeVisible();
    // Person row with a link to the concept page and a match-level badge.
    const personRow = page.locator("#concept-matches tr", { hasText: "Person" }).first();
    await expect(personRow).toBeVisible();
    await expect(personRow.locator('a[href="/Person/"]')).toBeVisible();
    await expect(personRow.locator(".badge")).toBeVisible();
  });

  test("OpenSPP page shows documented gaps section", async ({ page }) => {
    await page.goto("/systems/openspp/");
    const heading = page.locator("h2", { hasText: "Documented gaps" });
    await expect(heading).toBeVisible();
    // Each gap row links to the v2 item it references.
    const gapRows = page.locator("#documented-gaps tbody tr");
    const count = await gapRows.count();
    expect(count).toBeGreaterThan(0);
  });
});

test.describe("Vocab page links to system pages", () => {
  test("system mapping headings link to system pages", async ({ page }) => {
    await page.goto("/vocab/sex/");

    // System mapping headings should be links
    const opensppLink = page.locator('h3 a[href="/systems/openspp/"]');
    await expect(opensppLink).toBeVisible();
    await expect(opensppLink).toHaveText("OpenSPP");
  });

  test("language page explains the OpenSPP and FHIR code representations", async ({ page }) => {
    await page.goto("/vocab/language/");

    const comparison = page.locator("#same-standard");
    await expect(comparison.getByRole("link", { name: "OpenSPP" })).toBeVisible();
    await expect(comparison).toContainText("Set 3");
    await expect(comparison).toContainText("Set 1");
    await expect(page.getByText(/uses BCP 47 language tags/)).toBeVisible();
  });

  test("payment crosswalk preserves the FHIR receipt and reconciliation caveats", async ({ page }) => {
    await page.goto("/vocab/payment-status/");

    const paid = page.locator("#sysmap-fhir_r4-paid");
    const cleared = page.locator("#sysmap-fhir_r4-cleared");
    await expect(paid).toContainText("FHIR paid records dispatch");
    await expect(cleared).toContainText("Review required");
    await expect(cleared).toContainText("independent reconciliation evidence");
    const source = page.getByText("Mapping source and version · 4.0.1", { exact: true });
    await source.click();
    await expect(page.locator('a[href="https://hl7.org/fhir/R4/codesystem-payment-status.json"]')).toBeVisible();
  });

  test("OpenCRVS V2 describes V1-only mapping gaps", async ({ page }) => {
    await page.goto("/systems/opencrvs/");

    const table = page.locator("#vocabularies");
    await expect(table).toContainText("crvs/registration-status");
    await expect(table).toContainText("crvs/civil-status-record-type");
    await expect(table.getByText("gender-type", { exact: true })).toHaveCount(0);
    await expect(table.getByText("payment-status", { exact: true })).toHaveCount(0);
    await expect(page.locator("#documented-gaps")).toContainText("V2 event service does not model fee payments");
  });
});

test.describe("Footer", () => {
  test("footer includes systems link", async ({ page }) => {
    await page.goto("/");
    const footerLink = page.locator('footer a[href="/systems/"]');
    await expect(footerLink).toBeVisible();
    await expect(footerLink).toHaveText("Systems");
  });
});
