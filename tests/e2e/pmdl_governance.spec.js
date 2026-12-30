const { test, expect } = require("@playwright/test");
const path = require("path");

const DASHBOARD_FILE_URL = "file://" + path.resolve(__dirname, "../../src/dashboard/index.html");

test.describe("PMDL v0.3 Retention & Pipeline Resource Limits Dashboard UI", () => {
    test("renders retention summary, hold/restore/dry-run, and pipeline OOM/clamped run history", async ({ page }) => {
        await page.addInitScript(() => {
            window.sessionStorage.setItem("auth_token", "test-token");
            window.sessionStorage.setItem("agent_id", "cmd-e2e");
            window.sessionStorage.setItem("expires_at", new Date(Date.now() + 3600 * 1000).toISOString());
        });

        await page.route("**/api/v1/**", async (route) => {
            const url = route.request().url();
            const method = route.request().method();

            if (url.includes("/retention/projects/default-theater/summary")) {
                return route.fulfill({
                    status: 200,
                    contentType: "application/json",
                    body: JSON.stringify({
                        data: {
                            project_id: "default-theater",
                            counts: { active: 2, expiring_within_24h: 1, held: 1, soft_deleted: 1, purged_tombstones: 0 },
                            datasets: [
                                {
                                    dataset_id: "swarm_telemetry",
                                    tier: "BRONZE",
                                    effective_ttl_expression: "30d",
                                    granularity: "TIMESTAMP_COLUMN",
                                    retention_hold: false,
                                    lifecycle_status: "SOFT_DELETED",
                                },
                            ],
                        },
                    }),
                });
            }
            if (url.includes("/retention/projects/default-theater/cleanup/runs")) {
                return route.fulfill({
                    status: 200,
                    contentType: "application/json",
                    body: JSON.stringify({
                        data: [
                            {
                                run_id: "cleanup-abc123",
                                trigger_type: "DRY_RUN",
                                status: "SUCCESS",
                                datasets_purged: 1,
                                bytes_reclaimed: 2048,
                            },
                        ],
                    }),
                });
            }
            if (url.includes("/retention/projects/default-theater/cleanup") && method === "POST") {
                return route.fulfill({
                    status: 200,
                    contentType: "application/json",
                    body: JSON.stringify({
                        data: {
                            run_id: "dry-run-1",
                            trigger_type: "DRY_RUN",
                            status: "SUCCESS",
                            datasets_evaluated: 2,
                            datasets_soft_deleted: 1,
                            datasets_purged: 0,
                            skipped_held_count: 1,
                            bytes_reclaimed: 4096,
                        },
                    }),
                });
            }
            if (url.includes("/retention/projects/default-theater/datasets/swarm_telemetry/ttl") && method === "DELETE") {
                return route.fulfill({
                    status: 200,
                    contentType: "application/json",
                    body: JSON.stringify({
                        data: {
                            project_id: "default-theater",
                            dataset_id: "swarm_telemetry",
                            tier: "BRONZE",
                            policy_source: "TIER_DEFAULT",
                            effective_ttl_expression: "30d",
                            granularity: "INGESTION_AGE",
                            lifecycle_status: "ACTIVE",
                        },
                    }),
                });
            }
            if (url.includes("/pipelines/projects/default-theater/pl-1") && method === "PUT") {
                return route.fulfill({
                    status: 200,
                    contentType: "application/json",
                    body: JSON.stringify({
                        data: {
                            pipeline_id: "pl-1",
                            project_id: "default-theater",
                            name: "cleanse_telemetry",
                            stage: "BRONZE_TO_SILVER",
                            default_cpu_limit: 2.5,
                            default_memory_limit: "2g",
                        },
                    }),
                });
            }
            if (url.includes("/pipelines/projects/default-theater/pl-1/runs")) {
                return route.fulfill({
                    status: 200,
                    contentType: "application/json",
                    body: JSON.stringify({
                        data: [
                            {
                                run_id: "run-clamped-1",
                                status: "SUCCESS",
                                effective_cpu_limit: 4.0,
                                requested_cpu_limit: 6.0,
                                effective_memory_limit: "4g",
                                requested_memory_limit: "6g",
                                resource_clamped: true,
                                oom_killed: false,
                            },
                            {
                                run_id: "run-oom-137",
                                status: "FAILED",
                                exit_code: 137,
                                effective_cpu_limit: 1.5,
                                requested_cpu_limit: null,
                                effective_memory_limit: "128m",
                                requested_memory_limit: "128m",
                                resource_clamped: false,
                                oom_killed: true,
                                oom_diagnostic: "Out of Memory (OOM): Container killed (exit code 137) after exceeding effective memory limit of 128m.",
                            },
                        ],
                    }),
                });
            }
            if (url.includes("/pipelines/projects/default-theater")) {
                return route.fulfill({
                    status: 200,
                    contentType: "application/json",
                    body: JSON.stringify({
                        data: [
                            {
                                pipeline_id: "pl-1",
                                project_id: "default-theater",
                                name: "cleanse_telemetry",
                                stage: "BRONZE_TO_SILVER",
                                default_cpu_limit: 1.5,
                                default_memory_limit: "1g",
                            },
                        ],
                    }),
                });
            }
            return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ data: [] }) });
        });

        await page.goto(DASHBOARD_FILE_URL);

        // Verify Retention panel interactions
        await page.click("#btn-retention-refresh");
        await expect(page.locator("#retention-counts")).toContainText("Soft-Deleted: 1");
        await expect(page.locator("#retention-datasets-body")).toContainText("swarm_telemetry");
        await expect(page.locator("#retention-datasets-body")).toContainText("Restore");

        await page.click("#btn-retention-dry-run");
        await expect(page.locator("#retention-cleanup-preview")).toBeVisible();
        await expect(page.locator("#retention-cleanup-preview")).toContainText("reclaimed=4096 B");

        // Verify Clear TTL Override action (T045)
        await page.locator("#retention-datasets-body button", { hasText: "Clear TTL" }).click();
        await expect(page.locator("#retention-status-msg")).toContainText("Loaded retention summary");

        // Verify Pipelines panel interactions (CLAMPED badge, OOM banner & Update Defaults T043)
        await page.click("#btn-pipelines-refresh");
        await expect(page.locator("#pipeline-runs-body")).toContainText("CLAMPED");
        await expect(page.locator("#pipeline-runs-body")).toContainText("OOM (137)");
        await expect(page.locator("#pipeline-oom-banner")).toBeVisible();
        await expect(page.locator("#pipeline-oom-banner")).toContainText("128m");

        await page.fill("#pl-upd-cpu", "2.5");
        await page.fill("#pl-upd-mem", "2g");
        await page.click("#btn-pipeline-update");
        await expect(page.locator("#pipelines-status-msg")).toContainText("Loaded 1 pipeline");
    });
});
