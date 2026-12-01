import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

test.describe("AirScope Lab Real-Browser End-to-End Suite", () => {
  test("completes full scientific workbench flow: discovery, ingestion, quality, anomalies, analytics, workspaces, runs, CSV/PDF exports, and toggles", async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");

    // 1. Overview & Health
    await expect(page.getByText("API Connected")).toBeVisible();
    await expect(page.getByText("Karve Road, Pune - MPCB")).toBeVisible();
    await expect(page.getByText("Bhosari, Pune - MPCB")).toBeVisible();

    // 2. Dark / Light Theme toggle
    const themeButton = page.getByRole("button", { name: /Switch to light theme/i });
    await themeButton.click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(false);
    await page.getByRole("button", { name: /Switch to dark theme/i }).click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);

    // 3. Timezone toggle (IST -> UTC -> IST)
    const tzButton = page.getByRole("button", { name: /TZ:/ });
    await expect(tzButton).toContainText("IST");
    await tzButton.click();
    await expect(tzButton).toContainText("UTC");
    await tzButton.click();
    await expect(tzButton).toContainText("IST");

    // 4. Explore Stations -> select Karve Road -> Open Workbench for PM2.5 (#501)
    const primaryNav = page.getByRole("navigation", { name: "Primary workbench navigation" });
    await primaryNav.getByRole("button", { name: "Explore Stations" }).click();
    await page.getByText("Karve Road, Pune - MPCB").first().click();
    await expect(page.getByText("18.5089, 73.8165")).toBeVisible();
    await expect(page.getByText(/CC BY 4\.0/).first()).toBeVisible();
    await page.getByRole("button", { name: "Open Workbench" }).first().click();

    // 5. Sensor Workbench -> Valid Zero preservation + Provenance + Ingest & Deduplicate
    await expect(page.getByText("Valid Zero", { exact: true })).toBeVisible();
    await expect(page.getByText("Provenance & License Metadata")).toBeVisible();
    await expect(page.getByText(/OpenAQ API v3/).first()).toBeVisible();
    await page.getByRole("button", { name: "Ingest & Deduplicate" }).click();
    await expect(page.getByText(/Persisted Run/i)).toBeVisible({
      timeout: 10_000,
    });

    // 6. Data Quality view + methodology explanation
    await primaryNav.getByRole("button", { name: "Data Quality" }).click();
    await expect(page.getByText(/Grade:/i)).toBeVisible();
    await page.getByRole("button", { name: /Explain scoring methodology/i }).click();
    await expect(page.getByText("Quality Scoring Formula")).toBeVisible();

    // 7. Anomaly Analysis view + spike & disclaimer verification
    await primaryNav.getByRole("button", { name: "Anomaly Analysis" }).click();
    await expect(
      page.getByText(
        /Statistical flags require investigation\. These results do not confirm sensor failure/i
      )
    ).toBeVisible();
    await expect(page.getByText(/285/).first()).toBeVisible();

    // 8. Historical Analytics view
    await primaryNav.getByRole("button", { name: "Historical Analytics" }).click();
    await page.getByRole("button", { name: "monthly View" }).click();
    await expect(page.getByText(/Monthly Mean, Min & Max/i)).toBeVisible();

    // 9. Research Workspace CRUD, Restore, Execute 2 Runs, Compare, Verified CSV & PDF Downloads, Delete
    await primaryNav.getByRole("button", { name: "Research Workspace" }).click();
    const wsName = "E2E Pune Audit";
    await page.getByPlaceholder(/Pune PM2\.5 Winter Audit/i).fill(wsName);
    await page.getByRole("button", { name: /Save Workspace/i }).click();
    await expect(page.getByText(wsName).first()).toBeVisible();

    // Restore saved workspace
    await page.getByRole("button", { name: /Restore/i }).first().click();
    await expect(page.getByText(new RegExp(`Restored workspace "${wsName}"`, "i"))).toBeVisible();

    // Execute Run 1 (IST, from saved workspace)
    await page.getByRole("button", { name: /Execute Run/i }).first().click();
    await expect(page.getByRole("button", { name: "CSV: Measurements" }).first()).toBeVisible({
      timeout: 15_000,
    });

    // Toggle to UTC and Execute Run 2 ("Run Current Scope Now") so Run Comparison compares IST vs UTC
    await page.getByRole("button", { name: /TZ:/ }).click();
    await expect(page.getByRole("button", { name: /TZ:/ })).toContainText("UTC");
    await page.getByRole("button", { name: /Run Current Scope Now/i }).click();
    await expect(
      page.getByRole("heading", { name: /Research Run History \(2\)/i })
    ).toBeVisible({ timeout: 15_000 });

    // Compare Runs
    await page.getByRole("button", { name: /Compare Runs/i }).click();
    await expect(page.getByText(/Configuration Differences/i)).toBeVisible();

    // AI Context status (disabled by default, zero leakage)
    await expect(page.getByText(/Status: disabled/i)).toBeVisible();

    // Real CSV Download Verification (pinned Phase 6 snapshot manifest)
    const [csvDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "CSV: Measurements" }).first().click(),
    ]);
    expect(csvDownload.suggestedFilename()).toMatch(/^airscope_run_.*_measurements\.csv$/);
    const csvPath = await csvDownload.path();
    expect(csvPath).toBeTruthy();
    const csvContent = await readFile(csvPath!, "utf-8");
    expect(csvContent).toContain("# snapshot_integrity=complete");
    expect(csvContent).toContain("value");
    expect(csvContent).toContain(",0.0,");

    // Real PDF Download Verification
    const [pdfDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: /Download PDF Report/i }).first().click(),
    ]);
    expect(pdfDownload.suggestedFilename()).toMatch(/^airscope_report_.*\.pdf$/);
    const pdfPath = await pdfDownload.path();
    expect(pdfPath).toBeTruthy();
    const pdfBytes = await readFile(pdfPath!);
    expect(pdfBytes.subarray(0, 5).toString("ascii")).toBe("%PDF-");
    expect(pdfBytes.byteLength).toBeGreaterThan(1500);

    // Delete saved workspace cleanly
    await page.getByRole("button", { name: `Delete workspace ${wsName}` }).click();
    await expect(page.getByRole("button", { name: `Delete workspace ${wsName}` })).toHaveCount(0);

    // Verify no unexpected horizontal overflow on desktop
    const desktopOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth
    );
    expect(desktopOverflow).toBeLessThanOrEqual(2);
    expect(pageErrors).toEqual([]);
  });

  test("responsive tablet & mobile navigation drawer and zero horizontal overflow", async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    page.on("pageerror", (err) => pageErrors.push(err.message));

    // Tablet layout (768x1024)
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.goto("/");
    await expect(page.getByText("API Connected")).toBeVisible();
    const tabletOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth
    );
    expect(tabletOverflow).toBeLessThanOrEqual(2);

    // Mobile layout (390x844)
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Open navigation menu" }).click();
    const drawer = page.getByLabel("Mobile navigation drawer");
    await expect(drawer).toBeVisible();
    await drawer.getByRole("button", { name: "About & Methodology" }).click();
    await expect(drawer).toBeHidden();
    await expect(page.getByText("About AirScope Lab & Scientific Methodology")).toBeVisible();

    const mobileOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth
    );
    expect(mobileOverflow).toBeLessThanOrEqual(2);
    expect(pageErrors).toEqual([]);
  });

  test("handles backend offline state gracefully with Retry button", async ({ page }) => {
    await page.route("**/api/v1/health", (route) => route.abort("failed"));
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/");

    await expect(page.getByText("Backend Unavailable")).toBeVisible();
    await expect(page.getByRole("button", { name: /Retry/i })).toBeVisible();
  });
});
