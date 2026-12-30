/* PMDL v0.2.0 Retention & TTL Governance Dashboard Controller */

(function () {
    function activeProject() {
        if (typeof getActiveProjectId === "function") {
            return getActiveProjectId();
        }
        const el = document.getElementById("project-id-input");
        return (el && el.value.trim()) || "default-theater";
    }

    function authHeaders(isJson) {
        const base = (window.authManager && window.authManager.getAuthHeader()) || {};
        return isJson ? { "Content-Type": "application/json", ...base } : base;
    }

    function setStatus(text, isError) {
        const el = document.getElementById("retention-status-msg");
        if (!el) return;
        el.textContent = text;
        el.style.color = isError ? "#f87171" : "#86efac";
    }

    function renderCounts(counts) {
        const el = document.getElementById("retention-counts");
        if (!el) return;
        el.replaceChildren();
        const entries = [
            ["Active", counts.active ?? 0],
            ["Expiring <24h", counts.expiring_within_24h ?? 0],
            ["Held", counts.held ?? 0],
            ["Soft-Deleted", counts.soft_deleted ?? 0],
            ["Tombstones", counts.purged_tombstones ?? 0],
        ];
        for (const [label, val] of entries) {
            const badge = document.createElement("span");
            badge.style.padding = "0.15rem 0.45rem";
            badge.style.borderRadius = "4px";
            badge.style.background = "#1f2937";
            badge.style.border = "1px solid #374151";
            badge.textContent = `${label}: ${val}`;
            el.appendChild(badge);
        }
    }

    function renderDatasets(datasets) {
        const tbody = document.getElementById("retention-datasets-body");
        if (!tbody) return;
        tbody.replaceChildren();
        if (!datasets || datasets.length === 0) {
            const tr = document.createElement("tr");
            const td = document.createElement("td");
            td.colSpan = 5;
            td.textContent = "No governed datasets found";
            tr.appendChild(td);
            tbody.appendChild(tr);
            return;
        }
        for (const ds of datasets) {
            const tr = document.createElement("tr");
            for (const val of [ds.dataset_id, ds.tier, ds.effective_ttl_expression, ds.lifecycle_status]) {
                const td = document.createElement("td");
                td.textContent = String(val ?? "");
                tr.appendChild(td);
            }
            const actionsTd = document.createElement("td");
            actionsTd.style.display = "flex";
            actionsTd.style.gap = "0.25rem";

            const holdBtn = document.createElement("button");
            holdBtn.type = "button";
            holdBtn.className = "btn btn--secondary btn--sm";
            holdBtn.textContent = ds.retention_hold ? "Unhold" : "Hold";
            holdBtn.addEventListener("click", () => toggleDatasetHold(ds));
            actionsTd.appendChild(holdBtn);

            const clearBtn = document.createElement("button");
            clearBtn.type = "button";
            clearBtn.className = "btn btn--secondary btn--sm";
            clearBtn.textContent = "Clear TTL";
            clearBtn.addEventListener("click", () => clearDatasetTtl(ds));
            actionsTd.appendChild(clearBtn);

            if (ds.lifecycle_status === "SOFT_DELETED") {
                const restoreBtn = document.createElement("button");
                restoreBtn.type = "button";
                restoreBtn.className = "btn btn--primary btn--sm";
                restoreBtn.textContent = "Restore";
                restoreBtn.addEventListener("click", () => restoreDataset(ds));
                actionsTd.appendChild(restoreBtn);
            }
            tr.appendChild(actionsTd);
            tbody.appendChild(tr);
        }
    }

    function renderAuditRuns(runs) {
        const tbody = document.getElementById("retention-audit-body");
        if (!tbody) return;
        tbody.replaceChildren();
        if (!runs || runs.length === 0) {
            const tr = document.createElement("tr");
            const td = document.createElement("td");
            td.colSpan = 5;
            td.textContent = "No cleanup runs recorded";
            tr.appendChild(td);
            tbody.appendChild(tr);
            return;
        }
        for (const run of runs) {
            const tr = document.createElement("tr");
            const cols = [
                String(run.run_id || "").slice(0, 8),
                run.trigger_type,
                run.status,
                String(run.datasets_purged ?? 0),
                `${run.bytes_reclaimed ?? 0} B`,
            ];
            for (const c of cols) {
                const td = document.createElement("td");
                td.textContent = String(c ?? "");
                tr.appendChild(td);
            }
            tbody.appendChild(tr);
        }
    }

    async function refreshRetention() {
        const pid = encodeURIComponent(activeProject());
        try {
            const [sumRes, runsRes] = await Promise.all([
                fetch(`${API_BASE}/retention/projects/${pid}/summary`, { headers: authHeaders(false) }),
                fetch(`${API_BASE}/retention/projects/${pid}/cleanup/runs?limit=10`, { headers: authHeaders(false) }),
            ]);
            if (!sumRes.ok) {
                const err = await sumRes.json().catch(() => ({}));
                throw new Error(err.detail || err.error || `HTTP ${sumRes.status}`);
            }
            const sumJson = await sumRes.json();
            const summary = sumJson.data || sumJson;
            renderCounts(summary.counts || {});
            renderDatasets(summary.datasets || []);

            if (runsRes.ok) {
                const runsJson = await runsRes.json();
                renderAuditRuns(runsJson.data || []);
            }
            setStatus(`Loaded retention summary for ${activeProject()}`, false);
        } catch (err) {
            setStatus(`Retention error: ${err.message}`, true);
        }
    }

    async function clearDatasetTtl(ds) {
        const pid = encodeURIComponent(activeProject());
        const did = encodeURIComponent(ds.dataset_id);
        try {
            const res = await fetch(
                `${API_BASE}/retention/projects/${pid}/datasets/${did}/ttl?tier=${encodeURIComponent(ds.tier)}`,
                { method: "DELETE", headers: authHeaders(false) }
            );
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `HTTP ${res.status}`);
            }
            setStatus(`Cleared TTL override for ${ds.dataset_id}`, false);
            await refreshRetention();
        } catch (err) {
            setStatus(`Clear TTL failed: ${err.message}`, true);
        }
    }

    async function toggleDatasetHold(ds) {
        const pid = encodeURIComponent(activeProject());
        const did = encodeURIComponent(ds.dataset_id);
        const nextHold = !ds.retention_hold;
        const reason = nextHold ? "Commander investigative hold" : "Hold released";
        try {
            const res = await fetch(`${API_BASE}/retention/projects/${pid}/datasets/${did}/hold`, {
                method: "PUT",
                headers: authHeaders(true),
                body: JSON.stringify({ tier: ds.tier, retention_hold: nextHold, reason }),
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `HTTP ${res.status}`);
            }
            setStatus(`${nextHold ? "Held" : "Released"} ${ds.dataset_id}`, false);
            await refreshRetention();
        } catch (err) {
            setStatus(`Hold failed: ${err.message}`, true);
        }
    }

    async function restoreDataset(ds) {
        const pid = encodeURIComponent(activeProject());
        const did = encodeURIComponent(ds.dataset_id);
        try {
            const res = await fetch(`${API_BASE}/retention/projects/${pid}/datasets/${did}/restore`, {
                method: "POST",
                headers: authHeaders(true),
                body: JSON.stringify({ tier: ds.tier, ttl_expression: "60d", retention_hold: false, reason: "Dashboard restore" }),
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `HTTP ${res.status}`);
            }
            setStatus(`Restored ${ds.dataset_id} with 60d TTL`, false);
            await refreshRetention();
        } catch (err) {
            setStatus(`Restore failed: ${err.message}`, true);
        }
    }

    async function triggerCleanup(dryRun) {
        const pid = encodeURIComponent(activeProject());
        try {
            const res = await fetch(`${API_BASE}/retention/projects/${pid}/cleanup`, {
                method: "POST",
                headers: authHeaders(true),
                body: JSON.stringify({ dry_run: dryRun, include_query_artifacts: true }),
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `HTTP ${res.status}`);
            }
            const json = await res.json();
            const run = json.data || json;
            const previewEl = document.getElementById("retention-cleanup-preview");
            if (previewEl) {
                previewEl.hidden = false;
                previewEl.textContent = `${run.trigger_type}: evaluated=${run.datasets_evaluated}, soft_deleted=${run.datasets_soft_deleted}, purged=${run.datasets_purged}, skipped_held=${run.skipped_held_count}, reclaimed=${run.bytes_reclaimed} B`;
            }
            setStatus(`${dryRun ? "Dry-run preview" : "Live cleanup"} completed (${run.status})`, false);
            await refreshRetention();
        } catch (err) {
            setStatus(`Cleanup failed: ${err.message}`, true);
        }
    }

    let theaterHeld = false;
    async function toggleTheaterHold() {
        const pid = encodeURIComponent(activeProject());
        theaterHeld = !theaterHeld;
        try {
            const res = await fetch(`${API_BASE}/retention/projects/${pid}/hold`, {
                method: "PUT",
                headers: authHeaders(true),
                body: JSON.stringify({
                    tier: "BRONZE",
                    retention_hold: theaterHeld,
                    reason: theaterHeld ? "Theater-wide investigative hold" : "Theater hold lifted",
                }),
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `HTTP ${res.status}`);
            }
            setStatus(`Theater hold ${theaterHeld ? "enabled" : "released"}`, false);
            await refreshRetention();
        } catch (err) {
            setStatus(`Theater hold failed: ${err.message}`, true);
        }
    }

    document.addEventListener("DOMContentLoaded", () => {
        const btnRefresh = document.getElementById("btn-retention-refresh");
        if (btnRefresh) btnRefresh.addEventListener("click", refreshRetention);

        const btnDry = document.getElementById("btn-retention-dry-run");
        if (btnDry) btnDry.addEventListener("click", () => triggerCleanup(true));

        const btnLive = document.getElementById("btn-retention-live-cleanup");
        if (btnLive) btnLive.addEventListener("click", () => triggerCleanup(false));

        const btnHold = document.getElementById("btn-retention-project-hold");
        if (btnHold) btnHold.addEventListener("click", toggleTheaterHold);

        const ttlForm = document.getElementById("retention-ttl-form");
        if (ttlForm) {
            ttlForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                const pid = encodeURIComponent(activeProject());
                const datasetId = document.getElementById("ret-dataset-id").value.trim();
                const tier = document.getElementById("ret-tier").value;
                const ttlExpression = document.getElementById("ret-ttl-expr").value.trim();
                const granularity = document.getElementById("ret-granularity").value;
                const tsCol = document.getElementById("ret-ts-col").value.trim();
                const payload = {
                    tier,
                    ttl_expression: ttlExpression,
                    granularity,
                    timestamp_column: granularity === "TIMESTAMP_COLUMN" ? tsCol : null,
                    grace_period_expression: "24h",
                };
                try {
                    const res = await fetch(
                        `${API_BASE}/retention/projects/${pid}/datasets/${encodeURIComponent(datasetId)}/ttl`,
                        { method: "PUT", headers: authHeaders(true), body: JSON.stringify(payload) }
                    );
                    if (!res.ok) {
                        const err = await res.json().catch(() => ({}));
                        throw new Error(err.detail || `HTTP ${res.status}`);
                    }
                    setStatus(`Saved TTL ${ttlExpression} for ${datasetId}`, false);
                    await refreshRetention();
                } catch (err) {
                    setStatus(`Save TTL failed: ${err.message}`, true);
                }
            });
        }

        const defForm = document.getElementById("retention-defaults-form");
        if (defForm) {
            defForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                const pid = encodeURIComponent(activeProject());
                const scope = document.getElementById("ret-def-scope").value;
                const tier = document.getElementById("ret-def-tier").value;
                const artifact = document.getElementById("ret-def-artifact").value;
                const ttlExpr = document.getElementById("ret-def-ttl").value.trim();
                const payload = {
                    target_scope: scope,
                    tier: scope === "TIER" ? tier : null,
                    query_artifact_type: scope === "QUERY_DATA" ? artifact : null,
                    ttl_expression: ttlExpr,
                    grace_period_expression: "24h",
                };
                try {
                    const res = await fetch(`${API_BASE}/retention/projects/${pid}/defaults`, {
                        method: "PUT",
                        headers: authHeaders(true),
                        body: JSON.stringify(payload),
                    });
                    if (!res.ok) {
                        const err = await res.json().catch(() => ({}));
                        throw new Error(err.detail || `HTTP ${res.status}`);
                    }
                    setStatus(`Saved ${scope} default TTL (${ttlExpr})`, false);
                    await refreshRetention();
                } catch (err) {
                    setStatus(`Save default failed: ${err.message}`, true);
                }
            });
        }
    });

    window.refreshRetentionPanel = refreshRetention;
})();
