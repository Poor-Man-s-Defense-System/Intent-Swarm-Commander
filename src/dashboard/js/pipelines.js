/* PMDL v0.3.0 Data Pipelines & Resource Limits Dashboard Controller */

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
        const el = document.getElementById("pipelines-status-msg");
        if (!el) return;
        el.textContent = text;
        el.style.color = isError ? "#f87171" : "#86efac";
    }

    function showOomBanner(message) {
        const el = document.getElementById("pipeline-oom-banner");
        if (!el) return;
        if (message) {
            el.hidden = false;
            el.textContent = message;
        } else {
            el.hidden = true;
            el.textContent = "";
        }
    }

    function renderRuns(runs) {
        const tbody = document.getElementById("pipeline-runs-body");
        if (!tbody) return;
        tbody.replaceChildren();
        showOomBanner(null);

        if (!runs || runs.length === 0) {
            const tr = document.createElement("tr");
            const td = document.createElement("td");
            td.colSpan = 5;
            td.textContent = "No pipeline runs recorded";
            tr.appendChild(td);
            tbody.appendChild(tr);
            return;
        }

        let firstOom = null;
        for (const run of runs) {
            const tr = document.createElement("tr");
            const cpuText = `${run.effective_cpu_limit} / ${run.requested_cpu_limit ?? "default"}`;
            const memText = `${run.effective_memory_limit} / ${run.requested_memory_limit ?? "default"}`;
            const flags = [];
            if (run.resource_clamped) flags.push("CLAMPED");
            if (run.oom_killed || run.exit_code === 137) {
                flags.push("OOM (137)");
                if (!firstOom) {
                    firstOom = run.oom_diagnostic || `OOM Kill (exit code 137) at ${run.effective_memory_limit}`;
                }
            }

            const cols = [
                String(run.run_id || "").slice(0, 8),
                run.status,
                cpuText,
                memText,
                flags.join(", ") || "OK",
            ];
            for (const c of cols) {
                const td = document.createElement("td");
                td.textContent = String(c ?? "");
                tr.appendChild(td);
            }
            tbody.appendChild(tr);
        }
        if (firstOom) {
            showOomBanner(firstOom);
        }
    }

    async function loadRuns(pipelineId) {
        if (!pipelineId) return;
        const pid = encodeURIComponent(activeProject());
        try {
            const res = await fetch(
                `${API_BASE}/pipelines/projects/${pid}/${encodeURIComponent(pipelineId)}/runs`,
                { headers: authHeaders(false) }
            );
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `HTTP ${res.status}`);
            }
            const json = await res.json();
            renderRuns(json.data || []);
        } catch (err) {
            setStatus(`Load runs failed: ${err.message}`, true);
        }
    }

    async function refreshPipelines() {
        const pid = encodeURIComponent(activeProject());
        try {
            const res = await fetch(`${API_BASE}/pipelines/projects/${pid}`, {
                headers: authHeaders(false),
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || err.error || `HTTP ${res.status}`);
            }
            const json = await res.json();
            const pipelines = json.data || [];
            const sel = document.getElementById("pl-run-select");
            if (sel) {
                sel.replaceChildren();
                for (const pl of pipelines) {
                    const opt = document.createElement("option");
                    opt.value = pl.pipeline_id;
                    const defCpu = pl.default_cpu_limit ?? "sys";
                    const defMem = pl.default_memory_limit ?? "sys";
                    opt.textContent = `${pl.name} (${defCpu} CPU / ${defMem})`;
                    sel.appendChild(opt);
                }
                if (pipelines.length > 0) {
                    await loadRuns(pipelines[0].pipeline_id);
                } else {
                    renderRuns([]);
                }
            }
            setStatus(`Loaded ${pipelines.length} pipeline(s) for ${activeProject()}`, false);
        } catch (err) {
            setStatus(`Pipelines error: ${err.message}`, true);
        }
    }

    document.addEventListener("DOMContentLoaded", () => {
        const btnRefresh = document.getElementById("btn-pipelines-refresh");
        if (btnRefresh) btnRefresh.addEventListener("click", refreshPipelines);

        const sel = document.getElementById("pl-run-select");
        if (sel) sel.addEventListener("change", () => loadRuns(sel.value));

        const createForm = document.getElementById("pipeline-create-form");
        if (createForm) {
            createForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                const pid = encodeURIComponent(activeProject());
                const name = document.getElementById("pl-name").value.trim();
                const stage = document.getElementById("pl-stage").value;
                const defCpuRaw = document.getElementById("pl-def-cpu").value.trim();
                const defMemRaw = document.getElementById("pl-def-mem").value.trim();
                const payload = {
                    name,
                    stage,
                    script_content: "print('ISC tactical pipeline')\n",
                    default_cpu_limit: defCpuRaw ? parseFloat(defCpuRaw) : null,
                    default_memory_limit: defMemRaw || null,
                };
                try {
                    const res = await fetch(`${API_BASE}/pipelines/projects/${pid}`, {
                        method: "POST",
                        headers: authHeaders(true),
                        body: JSON.stringify(payload),
                    });
                    if (!res.ok) {
                        const err = await res.json().catch(() => ({}));
                        throw new Error(err.detail || `HTTP ${res.status}`);
                    }
                    setStatus(`Created pipeline '${name}'`, false);
                    await refreshPipelines();
                } catch (err) {
                    setStatus(`Create pipeline failed: ${err.message}`, true);
                }
            });
        }

        const updateForm = document.getElementById("pipeline-update-form");
        if (updateForm) {
            updateForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                const pid = encodeURIComponent(activeProject());
                const plId = document.getElementById("pl-run-select").value;
                if (!plId) {
                    setStatus("Select a pipeline first", true);
                    return;
                }
                const cpuRaw = document.getElementById("pl-upd-cpu").value.trim();
                const memRaw = document.getElementById("pl-upd-mem").value.trim();
                const payload = {
                    default_cpu_limit: cpuRaw ? parseFloat(cpuRaw) : null,
                    default_memory_limit: memRaw || null,
                };
                try {
                    const res = await fetch(
                        `${API_BASE}/pipelines/projects/${pid}/${encodeURIComponent(plId)}`,
                        { method: "PUT", headers: authHeaders(true), body: JSON.stringify(payload) }
                    );
                    if (!res.ok) {
                        const err = await res.json().catch(() => ({}));
                        throw new Error(err.detail || `HTTP ${res.status}`);
                    }
                    setStatus(`Updated defaults for pipeline ${plId}`, false);
                    await refreshPipelines();
                } catch (err) {
                    setStatus(`Update pipeline failed: ${err.message}`, true);
                }
            });
        }

        const runForm = document.getElementById("pipeline-run-form");
        if (runForm) {
            runForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                const pid = encodeURIComponent(activeProject());
                const plId = document.getElementById("pl-run-select").value;
                if (!plId) {
                    setStatus("Select a pipeline first", true);
                    return;
                }
                const targetDataset = document.getElementById("pl-run-target").value.trim();
                const cpuRaw = document.getElementById("pl-run-cpu").value.trim();
                const memRaw = document.getElementById("pl-run-mem").value.trim();
                const payload = {
                    input_datasets: ["swarm_telemetry"],
                    target_dataset: targetDataset,
                    target_tier: "SILVER",
                    cpu_limit: cpuRaw ? parseFloat(cpuRaw) : null,
                    memory_limit: memRaw || null,
                };
                try {
                    const res = await fetch(
                        `${API_BASE}/pipelines/projects/${pid}/${encodeURIComponent(plId)}/run`,
                        { method: "POST", headers: authHeaders(true), body: JSON.stringify(payload) }
                    );
                    if (!res.ok) {
                        const err = await res.json().catch(() => ({}));
                        throw new Error(err.detail || `HTTP ${res.status}`);
                    }
                    const json = await res.json();
                    const run = json.data || json;
                    setStatus(
                        `Run ${String(run.run_id || "").slice(0, 8)} finished: ${run.status} (${run.effective_cpu_limit} CPU / ${run.effective_memory_limit})`,
                        run.status === "FAILED"
                    );
                    await loadRuns(plId);
                } catch (err) {
                    setStatus(`Trigger run failed: ${err.message}`, true);
                }
            });
        }
    });

    window.refreshPipelinesPanel = refreshPipelines;
})();
