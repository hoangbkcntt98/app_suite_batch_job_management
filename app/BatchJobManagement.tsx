"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import PythonArgsEditor from "./PythonArgsEditor";
import { packageConfigPath } from "./lib/jobLayout";
import ScriptExplorer from "./ScriptExplorer";
import {
  argsFromRows,
  argsToRows,
  emptyArgRow,
  exampleArgRows,
  getJobExample,
  type PythonArgRow,
} from "./lib/jobExamples";
import styles from "./page.module.css";

const BASE_PATH = "/batch-job-management";
const apiPath = (path: string) => `${BASE_PATH}${path}`;
const SCHEDULE_PRESETS = [
  { label: "Mỗi giờ", seconds: 3600 },
  { label: "Mỗi ngày", seconds: 86400 },
  { label: "Mỗi tuần", seconds: 604800 },
];

type BatchJob = {
  id: string;
  name: string;
  script_path: string;
  config_path: string;
  args: string[] | string;
  interval_seconds: number | null;
  run_once: boolean;
  enabled: boolean;
  next_run_at: string;
  last_run_at: string | null;
  running_count: number;
  last_status: string | null;
};

type BatchRun = {
  id: string;
  job_id: string;
  job_name: string;
  status: string;
  progress: number;
  stage: string | null;
  pid: number | null;
  log_path: string | null;
  error: string | null;
  started_at: string;
  finished_at: string | null;
};

type SubtaskRun = {
  id: number;
  schema: string;
  object_id: string | null;
  status: string;
  object_type: string | null;
  action: string | null;
  progress: number | null;
  log_path: string | null;
  started_at: string;
  is_completed: boolean;
};

type Overview = {
  defaultConfigPath: string;
  jobs: BatchJob[];
  runs: BatchRun[];
};

function prettyDate(value: string | null) {
  if (!value) return "Chưa chạy";
  return new Date(value).toLocaleString("vi-VN", {
    dateStyle: "short",
    timeStyle: "short",
  });
}

function intervalLabel(seconds: number | null) {
  const preset = SCHEDULE_PRESETS.find(item => item.seconds === seconds);
  return preset ? `⟳ ${preset.label}` : `⟳ ${seconds}s`;
}

function argsArray(value: BatchJob["args"]) {
  if (Array.isArray(value)) return value;
  try {
    const parsed: unknown = JSON.parse(value);
    return Array.isArray(parsed) ? parsed.map(String) : [];
  } catch {
    return [];
  }
}

async function readResponse<T>(response: Response): Promise<T> {
  const body = await response.text();
  if (!body) {
    throw new Error(`Server returned empty response (HTTP ${response.status}).`);
  }
  try {
    return JSON.parse(body) as T;
  } catch {
    const detail = body.trim().startsWith("<")
      ? "Server returned non-JSON response."
      : body.slice(0, 240);
    throw new Error(`${detail} (HTTP ${response.status}).`);
  }
}

export default function BatchJobManagement() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [subtaskRuns, setSubtaskRuns] = useState<SubtaskRun[]>([]);
  const [subtaskError, setSubtaskError] = useState("");
  const [pythonScripts, setPythonScripts] = useState<string[]>([]);
  const [scriptsLoaded, setScriptsLoaded] = useState(false);
  const [loadingScripts, setLoadingScripts] = useState(false);
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
  const [token, setToken] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [updatingJobId, setUpdatingJobId] = useState<string | null>(null);
  const [stoppingRunId, setStoppingRunId] = useState<string | null>(null);
  const [batchActivityJobId, setBatchActivityJobId] = useState("all");
  const [selectedBatchRunIds, setSelectedBatchRunIds] = useState<string[]>([]);
  const [selectedSubtaskRunKeys, setSelectedSubtaskRunKeys] = useState<string[]>([]);
  const [deletingBatchRuns, setDeletingBatchRuns] = useState(false);
  const [deletingSubtaskRuns, setDeletingSubtaskRuns] = useState(false);
  const [editingJobId, setEditingJobId] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [selectedLogKey, setSelectedLogKey] = useState("");
  const [logText, setLogText] = useState("");
  const [logError, setLogError] = useState("");
  const [loadingLogKey, setLoadingLogKey] = useState("");
  const [logTruncated, setLogTruncated] = useState(false);
  const [usageScript, setUsageScript] = useState("");
  const [usageText, setUsageText] = useState("");
  const [usageError, setUsageError] = useState("");
  const [loadingUsage, setLoadingUsage] = useState(false);
  const [name, setName] = useState("");
  const [scriptPath, setScriptPath] = useState("");
  const [configPath, setConfigPath] = useState("");
  const [argRows, setArgRows] = useState<PythonArgRow[]>([]);
  const example = getJobExample(scriptPath);
  const defaultConfig = packageConfigPath(scriptPath) ?? overview?.defaultConfigPath;
  const [runOnce, setRunOnce] = useState(false);
  const [intervalSeconds, setIntervalSeconds] = useState<number | "">(300);
  const refreshInProgress = useRef(false);

  const reloadPythonScripts = useCallback(async () => {
    setLoadingScripts(true);
    try {
      const response = await fetch(apiPath("/api/scripts"), {
        cache: "no-store",
      });
      const data = await readResponse<{ scripts: string[] }>(response);
      if (!response.ok) throw new Error("Không tải được danh sách Python file.");
      setPythonScripts(data.scripts);
      setScriptsLoaded(true);
    } finally {
      setLoadingScripts(false);
    }
  }, []);

  async function loadUsage(selectedScript: string) {
    if (!selectedScript) return;
    setUsageScript(selectedScript);
    setUsageText("");
    setUsageError("");
    setLoadingUsage(true);
    try {
      const response = await fetch(apiPath("/api/scripts/usage"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scriptPath: selectedScript }),
      });
      const data = await readResponse<{ usage?: string; message?: string }>(response);
      if (!response.ok) {
        setUsageError(data.message || "Không tải được usage của file Python.");
        return;
      }
      setUsageText(data.usage || "File không trả về usage.");
    } catch (error) {
      setUsageError(
        error instanceof Error ? error.message : "Không tải được usage của file Python.",
      );
    } finally {
      setLoadingUsage(false);
    }
  }

  const refresh = useCallback(async () => {
    const auth = await fetch(apiPath("/api/auth"), {
      cache: "no-store",
    });
    if (auth.status === 503) {
      setMessage("Thiếu BATCH_JOB_MANAGEMENT_TOKEN trong .env.");
      setAuthenticated(false);
      setLoading(false);
      return;
    }
    const authData = await readResponse<{ authenticated: boolean }>(auth);
    setAuthenticated(authData.authenticated);
    if (!authData.authenticated) {
      setLoading(false);
      return;
    }
    if (!scriptsLoaded) await reloadPythonScripts();
    const jobParams = new URLSearchParams();
    if (batchActivityJobId !== "all") {
      jobParams.set("job_id", batchActivityJobId);
    }
    const jobsUrl = jobParams.size
      ? apiPath(`/api/jobs?${jobParams.toString()}`)
      : apiPath("/api/jobs");
    const response = await fetch(jobsUrl, {
      cache: "no-store",
    });
    const data = await readResponse<Overview & { message?: string }>(response);
    if (!response.ok) throw new Error(data.message || "Không tải được job.");
    setOverview(data);
    try {
      const subtaskResponse = await fetch(
        apiPath("/api/subtask-runs"),
        { cache: "no-store" },
      );
      const subtaskData = await readResponse<{
        runs?: SubtaskRun[];
        message?: string;
      }>(subtaskResponse);
      if (!subtaskResponse.ok) {
        setSubtaskError(subtaskData.message || "Không tải được sub task activity.");
      } else {
        setSubtaskRuns(subtaskData.runs || []);
        setSubtaskError("");
      }
    } catch (error) {
      setSubtaskError(
        error instanceof Error ? error.message : "Không tải được sub task activity.",
      );
    }
    setMessage("");
    setLoading(false);
  }, [batchActivityJobId, reloadPythonScripts, scriptsLoaded]);

  const refreshNow = useCallback(async () => {
    if (refreshInProgress.current) return;
    refreshInProgress.current = true;
    setRefreshing(true);
    try {
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Lỗi tải dữ liệu.");
      setLoading(false);
    } finally {
      refreshInProgress.current = false;
      setRefreshing(false);
    }
  }, [refresh]);

  useEffect(() => {
    const initialTimer = window.setTimeout(() => void refreshNow(), 0);
    const timer = window.setInterval(refreshNow, 5000);
    return () => {
      window.clearTimeout(initialTimer);
      window.clearInterval(timer);
    };
  }, [refreshNow]);

  useEffect(() => {
    if (!selectedLogKey && !usageScript) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setSelectedLogKey("");
        setUsageScript("");
      }
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", closeOnEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", closeOnEscape);
    };
  }, [selectedLogKey, usageScript]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(apiPath("/api/auth"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token }),
      });
      const data = await readResponse<{ message?: string }>(response);
      if (!response.ok) {
        setMessage(data.message || "Đăng nhập thất bại.");
        return;
      }
      setToken("");
      setAuthenticated(true);
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Lỗi đăng nhập.");
    } finally {
      setBusy(false);
    }
  }

  async function createJob(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!scriptPath) {
      setMessage("Chọn file Python trong cây thư mục trước khi lưu.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(
        editingJobId
          ? apiPath(`/api/jobs/${editingJobId}`)
          : apiPath("/api/jobs"),
        {
        method: editingJobId ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...(editingJobId ? { edit: true } : {}),
          name,
          scriptPath,
          configPath,
          runOnce,
          intervalSeconds: runOnce ? null : intervalSeconds,
          args: argsFromRows(argRows),
        }),
      });
      const data = await readResponse<{ message?: string }>(response);
      if (!response.ok) {
        setMessage(data.message || "Không tạo được schedule.");
        return;
      }
      setName("");
      setScriptPath("");
      setConfigPath("");
      setArgRows([]);
      setRunOnce(false);
      setIntervalSeconds(300);
      setEditingJobId(null);
      await refresh();
      setMessage(
        editingJobId
          ? "Đã cập nhật job. Job vẫn paused; bật lại nếu muốn chạy."
          : runOnce
            ? "Đã lưu job one-time. Job sẽ chạy ngay một lần."
            : "Đã lưu schedule. Run đầu tiên bắt đầu sau interval.",
      );
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Lỗi tạo schedule.");
    } finally {
      setBusy(false);
    }
  }

  async function updateJob(id: string, body: Record<string, unknown>) {
    setUpdatingJobId(id);
    setMessage("");
    try {
      const response = await fetch(apiPath(`/api/jobs/${id}`), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await readResponse<{ message?: string }>(response);
      if (!response.ok) setMessage(data.message || "Không cập nhật được job.");
      else {
        await refresh();
        if (body.runNow === true) {
          setMessage("Đã xếp job để chạy ngay. Scheduler sẽ bắt đầu trong vài giây.");
        }
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Lỗi cập nhật job.");
    } finally {
      setUpdatingJobId(null);
    }
  }

  async function removeJob(id: string) {
    if (!window.confirm("Xóa schedule này và lịch sử run của nó?")) return;
    try {
      const response = await fetch(apiPath(`/api/jobs/${id}`), {
        method: "DELETE",
      });
      const data = await readResponse<{ message?: string }>(response);
      if (!response.ok) setMessage(data.message || "Không xóa được job.");
      else await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Lỗi xóa job.");
    }
  }

  function editJob(job: BatchJob) {
    setEditingJobId(job.id);
    setName(job.name);
    setScriptPath(job.script_path);
    setConfigPath(job.config_path);
    setArgRows(argsToRows(argsArray(job.args), job.script_path));
    setRunOnce(job.run_once);
    setIntervalSeconds(job.interval_seconds ?? "");
    setMessage("Chỉnh sửa chỉ khả dụng khi job paused và không có run đang chạy.");
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
  }

  function cancelEdit() {
    setEditingJobId(null);
    setName("");
    setScriptPath("");
    setConfigPath("");
    setArgRows([]);
    setRunOnce(false);
    setIntervalSeconds(300);
    setMessage("");
  }

  async function stopRun(id: string) {
    setStoppingRunId(id);
    setMessage("");
    try {
      const response = await fetch(
        apiPath(`/api/runs/${id}/stop`),
        { method: "POST" },
      );
      const data = await readResponse<{ message?: string }>(response);
      if (!response.ok) {
        setMessage(data.message || "Không dừng được run.");
      } else {
        await refresh();
        setMessage("Đã gửi yêu cầu dừng run.");
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Lỗi dừng run.");
    } finally {
      setStoppingRunId(null);
    }
  }

  async function loadRunLog(
    source: "batch" | "subtask",
    id: string | number,
    schema?: string,
  ) {
    const key = `${source}:${schema || ""}:${id}`;
    setSelectedLogKey(key);
    setLoadingLogKey(key);
    setLogText("");
    setLogError("");
    setLogTruncated(false);
    try {
      const params = new URLSearchParams({ source, id: String(id) });
      if (schema) params.set("schema", schema);
      const response = await fetch(
        apiPath(`/api/logs?${params.toString()}`),
        { cache: "no-store" },
      );
      const data = await readResponse<{
        log?: string;
        truncated?: boolean;
        message?: string;
      }>(response);
      if (!response.ok) throw new Error(data.message || "Không tải được log.");
      setLogText(data.log || "");
      setLogTruncated(data.truncated === true);
    } catch (error) {
      setLogError(error instanceof Error ? error.message : "Không tải được log.");
    } finally {
      setLoadingLogKey("");
    }
  }

  async function deleteSelectedBatchRuns() {
    if (
      selectedBatchRunIds.length === 0 ||
      !window.confirm(`Xóa ${selectedBatchRunIds.length} batch run đã chọn?`)
    ) {
      return;
    }
    setDeletingBatchRuns(true);
    try {
      const response = await fetch(apiPath("/api/runs"), {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ids: selectedBatchRunIds }),
      });
      const data = await readResponse<{
        deletedCount?: number;
        skippedCount?: number;
        message?: string;
      }>(response);
      if (!response.ok) throw new Error(data.message || "Không xóa được batch activity.");
      setSelectedBatchRunIds([]);
      await refresh();
      setMessage(
        `Đã xóa ${data.deletedCount || 0} batch run.` +
          (data.skippedCount ? ` Bỏ qua ${data.skippedCount} run đang chạy.` : ""),
      );
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Không xóa được batch activity.");
    } finally {
      setDeletingBatchRuns(false);
    }
  }

  async function deleteSelectedSubtaskRuns() {
    const selectedRuns = subtaskRuns.filter((run) =>
      selectedSubtaskRunKeys.includes(`${run.schema}:${run.id}`),
    );
    if (
      selectedRuns.length === 0 ||
      !window.confirm(`Xóa ${selectedRuns.length} sub task run đã chọn?`)
    ) {
      return;
    }
    setDeletingSubtaskRuns(true);
    try {
      const response = await fetch(apiPath("/api/subtask-runs"), {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          runs: selectedRuns.map(({ schema, id }) => ({ schema, id })),
        }),
      });
      const data = await readResponse<{
        deletedCount?: number;
        skippedCount?: number;
        message?: string;
      }>(response);
      if (!response.ok) {
        throw new Error(data.message || "Không xóa được sub task activity.");
      }
      setSelectedSubtaskRunKeys([]);
      await refresh();
      setMessage(
        `Đã xóa ${data.deletedCount || 0} sub task run.` +
          (data.skippedCount ? ` Bỏ qua ${data.skippedCount} run chưa hoàn tất.` : ""),
      );
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Không xóa được sub task activity.",
      );
    } finally {
      setDeletingSubtaskRuns(false);
    }
  }

  async function signOut() {
    await fetch(apiPath("/api/auth"), { method: "DELETE" });
    setAuthenticated(false);
    setOverview(null);
  }

  if (loading) return <main className={styles.page}><p className={styles.loading} role="status">Đang tải bảng điều khiển...</p></main>;

  if (!authenticated) {
    return (
      <main className={styles.page}>
        <section className={styles.login}>
          <p className={styles.kicker}>BATCH JOB MANAGEMENT / PRIVATE</p>
          <h1>Job control room.</h1>
          <p>Nhập access token cấu hình bằng `BATCH_JOB_MANAGEMENT_TOKEN`.</p>
          {message && <p className={styles.error}>{message}</p>}
          <form onSubmit={signIn}>
            <label htmlFor="access-token">Access token</label>
            <input
              id="access-token"
              type="password"
              autoComplete="current-password"
              value={token}
              onChange={(event) => setToken(event.target.value)}
              required
            />
            <button disabled={busy}>{busy ? "Đang xác thực..." : "Mở bảng điều khiển"}</button>
          </form>
        </section>
      </main>
    );
  }

  const jobs = overview?.jobs || [];
  const statusOrder: Record<string, number> = {
    running: 0,
    completed: 1,
    failed: 2,
  };
  const runs = [...(overview?.runs || [])].sort(
    (a, b) => (statusOrder[a.status] ?? 3) - (statusOrder[b.status] ?? 3),
  );
  const selectableBatchRunIds = runs
    .filter((run) => run.status !== "running" && run.status !== "stopping")
    .map((run) => run.id);
  const selectableSubtaskRunKeys = subtaskRuns
    .filter((run) => run.is_completed)
    .map((run) => `${run.schema}:${run.id}`);
  const activeRuns = runs.filter((run) => run.status === "running").length;
  const enabledJobs = jobs.filter((job) => job.enabled).length;

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <Link className={styles.wordmark} href="/"><span className={styles.brandMark} aria-hidden="true">▦</span><span>N / WORKSPACE</span></Link>
        <div className={styles.headerRight}>
          <span className={styles.live}><i /> AUTO REFRESH / 5S</span>
          <button
            className={styles.refreshNow}
            disabled={refreshing}
            onClick={() => void refreshNow()}
          >
            {refreshing ? "Đang tải..." : "Refresh now"}
          </button>
          <button className={styles.signOut} onClick={signOut}>Thoát</button>
        </div>
      </header>

      <section className={styles.hero}>
        <div>
          <p className={styles.kicker}>OPERATIONS / SCHEDULED WORK</p>
          <h1>Batch jobs,<br /><em>under control.</em></h1>
          <p className={styles.intro}>Lưu schedule vào database, chạy Python theo interval, theo dõi tiến độ từng run.</p>
        </div>
        <div className={styles.heroStamp} aria-label={`${activeRuns} run đang chạy`}>
          <span>QUEUE</span>
          <strong>{String(activeRuns).padStart(2, "0")}</strong>
          <small>RUNNING NOW</small>
        </div>
      </section>

      <section className={styles.metrics}>
        <article><small>SCHEDULES</small><strong>{jobs.length}</strong></article>
        <article><small>ENABLED</small><strong>{enabledJobs}</strong></article>
        <article><small>ACTIVE RUNS</small><strong>{activeRuns}</strong></article>
        <article><small>RUN HISTORY</small><strong>{runs.length}</strong></article>
      </section>

      {message && <p className={styles.notice} role="status" aria-live="polite">{message}</p>}

      <div className={styles.layout}>
        <section className={styles.formCard}>
          <div className={styles.sectionHead}>
            <div><p className={styles.kicker}>01 / {editingJobId ? "EDIT SCHEDULE" : "NEW SCHEDULE"}</p><h2>{editingJobId ? "Sửa job" : "Tạo job"}</h2></div>
            <span className={styles.plus} aria-hidden="true">+</span>
          </div>
          <form className={styles.form} onSubmit={createJob}>
            <label>Tên job (bắt buộc)<input value={name} onChange={(event) => setName(event.target.value)} placeholder="Nightly catalog refresh" required maxLength={100} /></label>
            <ScriptExplorer
              key={editingJobId ?? "new"}
              scripts={pythonScripts}
              value={scriptPath}
              loading={loadingScripts}
              onSelect={(path) => {
                if (path === scriptPath) return;
                setScriptPath(path);
                setArgRows([]);
              }}
            />
            <div className={styles.scriptTools}>
              <button
                type="button"
                className={styles.refreshScripts}
                disabled={loadingScripts}
                onClick={() => {
                  void reloadPythonScripts().catch((error) =>
                    setMessage(
                      error instanceof Error
                        ? error.message
                        : "Không tải được danh sách Python file.",
                    ),
                  );
                }}
              >
                {loadingScripts ? "Đang tải..." : "Làm mới danh sách Python"}
              </button>
              <button
                type="button"
                className={styles.refreshScripts}
                disabled={!example || loadingUsage}
                onClick={() => void loadUsage(scriptPath)}
              >
                {loadingUsage ? "Đang tải usage..." : "Usage"}
              </button>
              <button
                type="button"
                className={styles.refreshScripts}
                disabled={!example}
                title="Điền mẫu tham số của job đang chọn."
                onClick={() => {
                  if (!example) return;
                  setArgRows(exampleArgRows(example));
                }}
              >
                Example params
              </button>
            </div>
            <small className={styles.hint}>
              Mỗi job nằm ở <code>jobs/&lt;tên&gt;/&lt;tên&gt;.py</code>. Thêm thư mục job rồi làm mới danh sách.
            </small>
            {scriptPath && !example && (
              <small className={styles.hint}>File này chưa đăng ký Usage và Example params.</small>
            )}
            <label>Config file (không bắt buộc)<input value={configPath} onChange={(event) => setConfigPath(event.target.value)} placeholder={defaultConfig || "config.json cạnh file Python"} /></label>
            <small className={styles.hint}>Để trống để dùng {scriptPath ? <code>{defaultConfig}</code> : "config.json của job đã chọn"}.</small>
            <label className={styles.checkboxLabel}>
              <input
                type="checkbox"
                checked={runOnce}
                onChange={(event) => setRunOnce(event.target.checked)}
              />
              Chạy một lần (one-time), không lặp theo lịch
            </label>
            <div className={styles.schedulePresets} aria-label="Chọn lịch lặp nhanh">
              {SCHEDULE_PRESETS.map(preset => (
                <button
                  type="button"
                  key={preset.seconds}
                  className={styles.schedulePreset}
                  aria-pressed={!runOnce && intervalSeconds === preset.seconds}
                  onClick={() => {
                    setRunOnce(false);
                    setIntervalSeconds(preset.seconds);
                  }}
                >
                  {preset.label}
                </button>
              ))}
            </div>
            <div className={styles.formSplit}>
              <label>
                Interval (giây, {runOnce ? "không cần với one-time" : "bắt buộc"})
                <input
                  type="number"
                  min={10}
                  max={2592000}
                  value={intervalSeconds}
                  onChange={(event) =>
                    setIntervalSeconds(
                      event.target.value === "" ? "" : Number(event.target.value)
                    )
                  }
                  required={!runOnce}
                  disabled={runOnce}
                />
              </label>
              <p>{runOnce ? "Job chạy một lần ngay sau khi lưu." : <>Run đầu tiên sau interval.<br />Giới hạn: 10 giây – 30 ngày.</>}</p>
            </div>
            <PythonArgsEditor
              rows={argRows}
              onChange={setArgRows}
              onAdd={() => setArgRows(rows => [...rows, emptyArgRow()])}
            />
            <small className={styles.hint}>Value trống sẽ bỏ tham số để job dùng default. Tham số bật/tắt nhận `true` hoặc `false`. Không nhập --config ở đây.</small>
            {example?.hint && <small className={styles.hint}>{example.hint}</small>}
            {editingJobId && <button type="button" className={styles.cancelEdit} onClick={cancelEdit}>Hủy sửa</button>}
            <button className={styles.primary} disabled={busy}>{busy ? "Đang lưu..." : editingJobId ? "Lưu thay đổi" : "Lưu schedule"}<span>↗</span></button>
          </form>
          <p className={styles.guardrail}>Chỉ chạy `.py` nằm trong thư mục `jobs/`. Arguments truyền trực tiếp, không qua shell.</p>
        </section>

        <section className={styles.scheduleCard}>
          <div className={styles.sectionHead}>
            <div><p className={styles.kicker}>02 / SCHEDULE REGISTRY</p><h2>Jobs đã lưu</h2></div>
            <span className={styles.count}>{jobs.length} TOTAL</span>
          </div>
          {jobs.length === 0 ? <div className={styles.empty}>Chưa có schedule. Tạo job đầu tiên ở form bên trái.</div> : (
            <div className={styles.jobList}>
              {jobs.map((job) => (
                <article className={styles.job} key={job.id}>
                  <div className={styles.jobTitle}>
                    <span className={`${styles.dot} ${job.enabled ? styles.dotOn : ""}`} aria-hidden="true" />
                    <div><h3>{job.name}</h3><code>{job.script_path}</code></div>
                    <span className={`${styles.state} ${job.enabled ? styles.stateOn : ""}`}>{job.enabled ? "ENABLED" : "PAUSED"}</span>
                  </div>
                  <div className={styles.jobMeta}>
                    <span>{job.run_once ? "ONE-TIME" : intervalLabel(job.interval_seconds)}</span>
                    <span>Next {prettyDate(job.next_run_at)}</span>
                    <span>Last {prettyDate(job.last_run_at)}</span>
                    <span>{argsArray(job.args).length} args</span>
                  </div>
                  <div className={styles.jobConfig}><span>CONFIG</span><code>{job.config_path}</code></div>
                  {argsArray(job.args).length > 0 && (
                    <div className={styles.jobArgs}><span>ARGS</span><code>{argsArray(job.args).join(" ")}</code></div>
                  )}
                  <div className={styles.jobActions}>
                    <button
                      disabled={job.enabled || Number(job.running_count) > 0}
                      title={job.enabled || Number(job.running_count) > 0 ? "Pause job và đợi run kết thúc trước khi sửa." : "Sửa job"}
                      onClick={() => editJob(job)}
                    >
                      Edit
                    </button>
                    <button disabled={updatingJobId === job.id} onClick={() => void updateJob(job.id, { runNow: true })}>
                      {updatingJobId === job.id ? "Đang gửi..." : "Run now"}
                    </button>
                    <button disabled={updatingJobId === job.id} onClick={() => void updateJob(job.id, { enabled: !job.enabled })}>{job.enabled ? "Pause" : "Enable"}</button>
                    <button className={styles.delete} onClick={() => void removeJob(job.id)}>Delete</button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className={styles.runsCard}>
        <div className={styles.sectionHead}>
          <div><p className={styles.kicker}>03 / EXECUTION TELEMETRY</p><h2>Batch activity</h2></div>
          <div className={styles.activityFilters}>
            <label htmlFor="batch-activity-job">JOB</label>
            <select
              id="batch-activity-job"
              value={batchActivityJobId}
              onChange={(event) => {
                setBatchActivityJobId(event.target.value);
                setSelectedBatchRunIds([]);
              }}
            >
              <option value="all">All jobs</option>
              {jobs.map((job) => (
                <option value={job.id} key={job.id}>{job.name}</option>
              ))}
            </select>
            <span className={styles.count}>RUNS {runs.length}</span>
            <button
              className={styles.deleteSelected}
              disabled={selectedBatchRunIds.length === 0 || deletingBatchRuns}
              onClick={() => void deleteSelectedBatchRuns()}
            >
              {deletingBatchRuns ? "Deleting..." : `Delete selected (${selectedBatchRunIds.length})`}
            </button>
          </div>
        </div>
        {runs.length === 0 ? (
          <div className={styles.empty}>
            {batchActivityJobId === "all"
              ? "Batch run sẽ xuất hiện sau khi scheduler lấy schedule đến hạn."
              : "Không có batch run cho job đã chọn."}
          </div>
        ) : (
          <div className={styles.runTable}>
            <div className={styles.runHeader}>
              <input
                type="checkbox"
                aria-label="Select all completed batch runs"
                disabled={selectableBatchRunIds.length === 0}
                checked={
                  selectableBatchRunIds.length > 0 &&
                  selectableBatchRunIds.every((id) => selectedBatchRunIds.includes(id))
                }
                onChange={(event) =>
                  setSelectedBatchRunIds(
                    event.target.checked ? selectableBatchRunIds : [],
                  )
                }
              />
              <span>JOB / STAGE</span><span>STATUS</span><span>PROGRESS</span><span>STARTED</span><span>RUN ID</span><span>ACTIONS</span>
            </div>
            {runs.map((run) => (
              <article className={styles.run} key={run.id}>
                <input
                  type="checkbox"
                  aria-label={`Select batch run ${run.id}`}
                  checked={selectedBatchRunIds.includes(run.id)}
                  disabled={run.status === "running" || run.status === "stopping"}
                  onChange={(event) =>
                    setSelectedBatchRunIds((selected) =>
                      event.target.checked
                        ? [...selected, run.id]
                        : selected.filter((id) => id !== run.id),
                    )
                  }
                />
                <div className={styles.runName}><strong>{run.job_name}</strong><small>{run.stage || "starting"}{run.pid ? ` · pid ${run.pid}` : ""}</small>{run.error && <small className={styles.error}>{run.error}</small>}</div>
                <span className={`${styles.runState} ${run.status === "running" ? styles.runActive : ""}`}>{run.status}</span>
                <div className={styles.progressCell}><div className={styles.progress}><i style={{ width: `${Math.max(0, Math.min(100, run.progress))}%` }} /></div><small>{run.progress}%</small></div>
                <time>{prettyDate(run.started_at)}</time>
                <code title={run.id}>{run.id.slice(0, 8)}</code>
                <div className={styles.runActions}>
                  <button
                    className={styles.logButton}
                    disabled={!run.log_path || loadingLogKey === `batch::${run.id}`}
                    onClick={() => void loadRunLog("batch", run.id)}
                  >
                    {loadingLogKey === `batch::${run.id}` ? "Loading..." : "Load logs"}
                  </button>
                  {run.status === "running" && (
                    <button
                      className={styles.stopRun}
                      disabled={stoppingRunId === run.id || run.stage === "stopping"}
                      onClick={() => void stopRun(run.id)}
                    >
                      {stoppingRunId === run.id || run.stage === "stopping" ? "Stopping..." : "Stop"}
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className={styles.runsCard}>
        <div className={styles.sectionHead}>
          <div><p className={styles.kicker}>04 / JOB OUTPUT RECORDS</p><h2>Sub task activity</h2></div>
          <div className={styles.activityFilters}>
            <span className={styles.count}>LATEST {subtaskRuns.length} / 100</span>
            <button
              className={styles.deleteSelected}
              disabled={selectedSubtaskRunKeys.length === 0 || deletingSubtaskRuns}
              onClick={() => void deleteSelectedSubtaskRuns()}
            >
              {deletingSubtaskRuns ? "Deleting..." : `Delete selected (${selectedSubtaskRunKeys.length})`}
            </button>
          </div>
        </div>
        {subtaskError ? (
          <p className={styles.notice}>{subtaskError}</p>
        ) : subtaskRuns.length === 0 ? (
          <div className={styles.empty}>Chưa có sub task run trong các schema cấu hình.</div>
        ) : (
          <div className={styles.runTable}>
            <div className={styles.subtaskHeader}>
              <input
                type="checkbox"
                aria-label="Select all completed subtask runs"
                disabled={selectableSubtaskRunKeys.length === 0}
                checked={
                  selectableSubtaskRunKeys.length > 0 &&
                  selectableSubtaskRunKeys.every((key) => selectedSubtaskRunKeys.includes(key))
                }
                onChange={(event) =>
                  setSelectedSubtaskRunKeys(
                    event.target.checked ? selectableSubtaskRunKeys : [],
                  )
                }
              />
              <span>OBJECT ID</span><span>STATUS</span><span>OBJECT TYPE</span>
              <span>ACTION</span><span>PROGRESS</span><span>STARTED</span><span>ACTIONS</span>
            </div>
            {subtaskRuns.map((run) => {
              const logKey = `subtask:${run.schema}:${run.id}`;
              const progress = Math.max(0, Math.min(100, run.progress || 0));
              const runKey = `${run.schema}:${run.id}`;
              return (
                <article className={styles.subtaskRun} key={`${run.schema}:${run.id}`}>
                  <input
                    type="checkbox"
                    aria-label={`Select subtask run ${run.id}`}
                    checked={selectedSubtaskRunKeys.includes(runKey)}
                    disabled={!run.is_completed}
                    onChange={(event) =>
                      setSelectedSubtaskRunKeys((selected) =>
                        event.target.checked
                          ? [...selected, runKey]
                          : selected.filter((key) => key !== runKey),
                      )
                    }
                  />
                  <code title={run.object_id || ""}>{run.object_id || "—"}</code>
                  <span className={`${styles.runState} ${run.status === "running" || run.status === "starting" ? styles.runActive : ""}`}>{run.status}</span>
                  <span data-label="OBJECT TYPE">{run.object_type || "—"}</span>
                  <span data-label="ACTION">{run.action || "—"}</span>
                  <div className={styles.progressCell}><div className={styles.progress}><i style={{ width: `${progress}%` }} /></div><small>{progress}%</small></div>
                  <time>{prettyDate(run.started_at)}</time>
                  <button
                    className={styles.logButton}
                    disabled={!run.log_path || loadingLogKey === logKey}
                    onClick={() => void loadRunLog("subtask", run.id, run.schema)}
                  >
                    {loadingLogKey === logKey ? "Loading..." : "Load logs"}
                  </button>
                </article>
              );
            })}
          </div>
        )}
      </section>

      {selectedLogKey && (
        <div
          className={styles.logOverlay}
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setSelectedLogKey("");
          }}
        >
          <section
            className={styles.logCard}
            role="dialog"
            aria-modal="true"
            aria-labelledby="log-viewer-title"
          >
            <div className={styles.sectionHead}>
              <div><p className={styles.kicker}>RUN OUTPUT</p><h2 id="log-viewer-title">Log viewer</h2></div>
              <button
                className={styles.logButton}
                onClick={() => setSelectedLogKey("")}
                autoFocus
              >
                Close
              </button>
            </div>
            {loadingLogKey === selectedLogKey ? (
              <p className={styles.hint}>Đang tải log...</p>
            ) : logError ? (
              <p className={styles.error}>{logError}</p>
            ) : (
              <>
                {logTruncated && <p className={styles.hint}>Hiện 64 KB cuối của log.</p>}
                <pre className={styles.logOutput}>{logText || "Log trống."}</pre>
              </>
            )}
          </section>
        </div>
      )}

      {usageScript && (
        <div
          className={styles.logOverlay}
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setUsageScript("");
          }}
        >
          <section
            className={styles.logCard}
            role="dialog"
            aria-modal="true"
            aria-labelledby="usage-viewer-title"
          >
            <div className={styles.sectionHead}>
              <div>
                <p className={styles.kicker}>PYTHON FILE USAGE</p>
                <h2 id="usage-viewer-title">{usageScript}</h2>
              </div>
              <button
                className={styles.logButton}
                onClick={() => setUsageScript("")}
                autoFocus
              >
                Close
              </button>
            </div>
            {loadingUsage ? (
              <p className={styles.hint}>Đang chạy `--help`...</p>
            ) : usageError ? (
              <p className={styles.error}>{usageError}</p>
            ) : (
              <pre className={styles.logOutput}>{usageText || "Usage trống."}</pre>
            )}
          </section>
        </div>
      )}

      <footer className={styles.footer}>
        <span>BATCH JOB MANAGEMENT / LOCAL PYTHON RUNNER</span>
        <span>RUNNER: <code>python jobs/batch_job_scheduler.py</code></span>
      </footer>
    </main>
  );
}
