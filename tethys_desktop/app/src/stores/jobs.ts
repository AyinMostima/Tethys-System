import { defineStore } from "pinia";
import { ref, computed } from "vue";
import { api } from "@/api/client";
import { useProjectsStore } from "./projects";
import { getSiteOutputDir, getSiteAudioDir, joinPath } from "@/utils/paths";

export type JobStatus =
  | "pending"
  | "running"
  | "paused"
  | "completed"
  | "failed"
  | "cancelled";

export interface Job {
  id: string;
  siteId: string;
  siteName?: string;  // Site name for status display
  status: JobStatus;
  type?: 'metrics' | 'sensitivity';  // Analysis type
  currentFile: number;
  totalFiles: number;
  currentBatch: number;
  totalBatches: number;
  currentFilename?: string;
  startedAt?: string;
  completedAt?: string;
  error?: string;
}

export const useJobsStore = defineStore("jobs", () => {
  // State
  const jobs = ref<Job[]>([]);
  const currentJobId = ref<string | null>(null);
  const activeJobIds = ref<string[]>([]);  // Track all active jobs in multi-site batch
  const currentStatus = ref<string>("Idle");
  const isAnalysisRunning = ref(false);

  // Results data loaded from completed analysis
  const resultsData = ref<any[]>([]);
  const resultsColumns = ref<string[]>([]);
  const resultsRowCount = ref(0); // Start of new state
  const executionLog = ref<{ time: string; message: string }[]>([]);

  // Sensitivity batch scheduler (limits concurrent site jobs to avoid desktop overload).
  const sensitivityQueue = ref<string[]>([]);
  const sensitivityRunSiteIds = ref<string[]>([]);
  const sensitivityMethod = ref<string>("grid");
  const sensitivityMaxParallelSites = ref<number>(1);
  const sensitivityProjectId = ref<string | null>(null);
  let sensitivityStarting = false;

  // Computed
  const currentJob = computed(() => {
    if (!currentJobId.value) return null;
    return jobs.value.find((j) => j.id === currentJobId.value) || null;
  });

  const isRunning = computed(() => {
    return isAnalysisRunning.value || currentJob.value?.status === "running";
  });

  const totalFiles = computed(() => {
    return jobs.value.reduce((sum, j) => sum + j.totalFiles, 0);
  });

  // Helper
  function appendLog(message: string) {
    executionLog.value.push({
      time: new Date().toLocaleTimeString(),
      message,
    });
    // Keep log size manageable
    if (executionLog.value.length > 1000) {
      executionLog.value.shift();
    }
  }

  function clearLog() {
    executionLog.value = [];
  }

  // Actions
  async function runAnalysis(): Promise<string | null> {
    const projectsStore = useProjectsStore();

    if (!projectsStore.currentProject) {
      currentStatus.value = "Error: No project selected";
      return null;
    }

    const project = projectsStore.currentProject;

    // Import config store for complete config
    const { useConfigStore } = await import("./config");
    const configStore = useConfigStore();

    // Build analysis request with complete config
    // CRITICAL: Clear checkpoint paths to let backend determine correct location
    const request = {
      config: {
        ...configStore.config,
        input: {
          ...configStore.config.input,
          audio_dir: project.audio_dir || configStore.config.input.audio_dir,
        },
        global: {
          ...configStore.config.global,
          // Force empty - backend will set to output_dir
          checkpoint_path: "",
          failed_files_checkpoint: "",
        },
      },
      input_dir: project.audio_dir || configStore.config.input.audio_dir,
      // Use relative path - backend resolves based on project_id
      output_dir: project.output_dir || "outputs",
      project_id: project.id,
    };

    isAnalysisRunning.value = true;
    currentStatus.value = "Starting analysis...";

    try {
      const response = await api.startAnalysis(request);

      if (response.data) {
        const backendJobId = response.data.job_id;

        // Create local job for tracking
        const job: Job = {
          id: backendJobId,
          siteId: project.id,
          status: "running",
          currentFile: 0,
          totalFiles: 0,
          currentBatch: 0,
          totalBatches: 0,
          startedAt: new Date().toISOString(),
        };

        jobs.value.push(job);
        currentJobId.value = backendJobId;
        currentStatus.value = "Analysis running...";

        // Start polling for status updates
        startPolling();

        return backendJobId;
      } else {
        currentStatus.value = `Error: ${response.error || "Unknown error"}`;
        isAnalysisRunning.value = false;
        return null;
      }
    } catch (e) {
      currentStatus.value = `Error: ${e instanceof Error ? e.message : "Unknown error"}`;
      isAnalysisRunning.value = false;
      return null;
    }
  }

  /**
   * Run batch analysis for multiple selected sites.
   * Each site gets its own analysis job with site-specific audio_dir and output_dir.
   */
  async function runBatchAnalysis(siteIds: string[]): Promise<string[]> {
    const projectsStore = useProjectsStore();
    const { useSitesStore } = await import("./sites");
    const sitesStore = useSitesStore();
    const { useConfigStore } = await import("./config");
    const configStore = useConfigStore();

    if (!projectsStore.currentProject) {
      currentStatus.value = "Error: No project selected";
      return [];
    }

    if (siteIds.length === 0) {
      currentStatus.value = "Error: No sites selected";
      return [];
    }

    // SAFETY: Force reset any stuck state before starting new analysis
    // This prevents the "stuck on second run" issue
    if (isAnalysisRunning.value) {
      console.warn("[JobsStore] Previous analysis state was stuck, forcing reset");
      stopPolling();
    }

    const createdJobIds: string[] = [];
    isAnalysisRunning.value = true;
    currentStatus.value = `Starting batch analysis for ${siteIds.length} sites...`;
    appendLog(`Starting batch analysis for ${siteIds.length} site(s)...`);

    // Process each selected site
    for (const siteId of siteIds) {
      const site = sitesStore.sites.find((s) => s.id === siteId);
      if (!site) {
        console.warn(`Site ${siteId} not found, skipping`);
        continue;
      }

      try {
        // Build analysis request for this specific site
        // CRITICAL: Clear checkpoint paths to let backend determine correct location
        const request = {
          config: {
            ...configStore.config,
            input: {
              ...configStore.config.input,
              audio_dir: site.audio_dir || "",
            },
            global: {
              ...configStore.config.global,
              // Force empty - backend will set to output_dir
              checkpoint_path: "",
              failed_files_checkpoint: "",
            },
            // Add site info for proper output structure
            site_name: site.name || site.id,
            project_name: projectsStore.currentProject!.name,
          },
          input_dir: site.audio_dir || "",
          // Use relative path - backend resolves to absolute
          output_dir: site.output_dir || getSiteOutputDir(site.output_dir, site.id),
          project_id: projectsStore.currentProject!.id,
        };

        const response = await api.startAnalysis(request);

        if (response.data) {
          const backendJobId = response.data.job_id;

          // Create local job for tracking
          const job: Job = {
            id: backendJobId,
            siteId: site.id,
            status: "running",
            currentFile: 0,
            totalFiles: site.file_count || 0,
            currentBatch: 0,
            totalBatches: 0,
            startedAt: new Date().toISOString(),
          };

          jobs.value.push(job);
          createdJobIds.push(backendJobId);
          appendLog(`Started job for site "${site.name}" (${site.file_count || 0} files, Job ID: ${backendJobId.slice(0,8)}...)`);
        }
      } catch (e) {
        console.error(`Failed to start analysis for site ${site.name}:`, e);
        appendLog(`Failed to start analysis for site ${site.name}: ${e}`);
      }
    }

    if (createdJobIds.length > 0) {
      currentJobId.value = createdJobIds[0];
      activeJobIds.value = [...createdJobIds];
      currentStatus.value = `Batch analysis running: ${createdJobIds.length} jobs started`;
      appendLog(`Batch started: ${createdJobIds.length} job(s) queued. Polling for status...`);
      startPolling();
    } else {
      isAnalysisRunning.value = false;
      currentStatus.value = "Failed to start any batch jobs";
    }

    return createdJobIds;
  }

  function _isTerminalStatus(status: JobStatus): boolean {
    return status === "completed" || status === "failed" || status === "cancelled";
  }

  async function _startSensitivityJobsUpToLimit(): Promise<void> {
    if (sensitivityStarting) return;
    if (sensitivityQueue.value.length === 0) return;

    const projectsStore = useProjectsStore();
    const project = projectsStore.currentProject;
    if (!project) return;

    sensitivityStarting = true;
    try {
      const { useSitesStore } = await import("./sites");
      const sitesStore = useSitesStore();
      const { useConfigStore } = await import("./config");
      const configStore = useConfigStore();

      const method =
        sensitivityMethod.value ||
        (configStore.config as any)?.analysis?.sensitivity?.method ||
        "grid";
      const projectId = sensitivityProjectId.value || project.id;

      while (sensitivityQueue.value.length > 0) {
        const runningCount = activeJobIds.value
          .map((id) => jobs.value.find((j) => j.id === id))
          .filter(
            (j) =>
              j &&
              j.type === "sensitivity" &&
              (j.status === "running" || j.status === "pending"),
          ).length;

        const capacity = (sensitivityMaxParallelSites.value || 1) - runningCount;
        if (capacity <= 0) break;

        const nextSiteId = sensitivityQueue.value.shift();
        if (!nextSiteId) break;

        const site = sitesStore.sites.find((s) => s.id === nextSiteId);
        const siteName = site?.name || nextSiteId;

        if (!site) {
          const placeholderId = `sensitivity_failed_${nextSiteId}_${Date.now()}`;
          jobs.value.push({
            id: placeholderId,
            siteId: nextSiteId,
            siteName,
            type: "sensitivity",
            status: "failed",
            currentFile: 0,
            totalFiles: 0,
            currentBatch: 0,
            totalBatches: 1,
            startedAt: new Date().toISOString(),
            completedAt: new Date().toISOString(),
            error: "Site not found",
          });
          activeJobIds.value = [...activeJobIds.value, placeholderId];
          if (!currentJobId.value) currentJobId.value = placeholderId;
          appendLog(`Sensitivity start failed for "${siteName}": Site not found`);
          continue;
        }

        const inputDir = getSiteAudioDir(site.audio_dir, project.audio_dir);
        const siteOutputDir = getSiteOutputDir(site.output_dir, site.id);
        const outputDir = joinPath(siteOutputDir, "sensitivity");

        try {
          const resp = await api.runSensitivityAnalysis(
            configStore.config,
            inputDir,
            outputDir,
            method,
            site.id,
            projectId,
          );

          if (resp.data?.job_id) {
            const jobId = resp.data.job_id;
            jobs.value.push({
              id: jobId,
              siteId: site.id,
              siteName: site.name,
              type: "sensitivity",
              status: "running",
              currentFile: 0,
              totalFiles: 0,
              currentBatch: 0,
              totalBatches: 1,
              startedAt: new Date().toISOString(),
            });
            activeJobIds.value = [...activeJobIds.value, jobId];
            if (!currentJobId.value) currentJobId.value = jobId;
            appendLog(
              `Sensitivity job started for "${site.name}" (Job ID: ${jobId.slice(0, 8)}...)`,
            );
          } else {
            const err = resp.error || "Unknown error";
            const placeholderId = `sensitivity_failed_${site.id}_${Date.now()}`;
            jobs.value.push({
              id: placeholderId,
              siteId: site.id,
              siteName: site.name,
              type: "sensitivity",
              status: "failed",
              currentFile: 0,
              totalFiles: 0,
              currentBatch: 0,
              totalBatches: 1,
              startedAt: new Date().toISOString(),
              completedAt: new Date().toISOString(),
              error: err,
            });
            activeJobIds.value = [...activeJobIds.value, placeholderId];
            if (!currentJobId.value) currentJobId.value = placeholderId;
            appendLog(`Sensitivity start failed for "${site.name}": ${err}`);
          }
        } catch (e) {
          const msg = e instanceof Error ? e.message : String(e);
          const placeholderId = `sensitivity_failed_${site.id}_${Date.now()}`;
          jobs.value.push({
            id: placeholderId,
            siteId: site.id,
            siteName: site.name,
            type: "sensitivity",
            status: "failed",
            currentFile: 0,
            totalFiles: 0,
            currentBatch: 0,
            totalBatches: 1,
            startedAt: new Date().toISOString(),
            completedAt: new Date().toISOString(),
            error: msg,
          });
          activeJobIds.value = [...activeJobIds.value, placeholderId];
          if (!currentJobId.value) currentJobId.value = placeholderId;
          appendLog(`Sensitivity start error for "${site.name}": ${msg}`);
        }
      }
    } finally {
      sensitivityStarting = false;
    }
  }

  async function runSensitivityBatch(
    siteIds: string[],
    options?: { method?: string; projectId?: string; maxParallelSites?: number },
  ): Promise<string[]> {
    const projectsStore = useProjectsStore();

    if (!projectsStore.currentProject) {
      currentStatus.value = "Error: No project selected";
      return [];
    }

    if (siteIds.length === 0) {
      currentStatus.value = "Error: No sites selected";
      return [];
    }

    // Reset any previous run state (avoid stuck UI).
    stopPolling();
    isAnalysisRunning.value = true;
    currentJobId.value = null;
    activeJobIds.value = [];

    const { useConfigStore } = await import("./config");
    const configStore = useConfigStore();

    const method =
      options?.method ||
      (configStore.config as any)?.analysis?.sensitivity?.method ||
      "grid";

    const cfgParallel = (configStore.config as any)?.analysis?.sensitivity?.parallel_sites;
    const requestedParallel = options?.maxParallelSites ?? cfgParallel ?? 1;
    const maxParallel = Math.max(1, Math.min(Number(requestedParallel) || 1, 10));

    sensitivityMethod.value = method;
    sensitivityProjectId.value = options?.projectId || projectsStore.currentProject.id;
    sensitivityMaxParallelSites.value = maxParallel;
    sensitivityRunSiteIds.value = [...siteIds];
    sensitivityQueue.value = [...siteIds];

    currentStatus.value = `Starting sensitivity analysis...`;
    appendLog(
      `Starting sensitivity analysis for ${siteIds.length} site(s) (method=${method}, parallel=${maxParallel}).`,
    );

    await _startSensitivityJobsUpToLimit();
    startPolling();

    return [...activeJobIds.value];
  }

  function startJob(
    siteId: string,
    totalFiles: number,
    totalBatches: number,
  ): Job {
    const job: Job = {
      id: crypto.randomUUID(),
      siteId,
      status: "running",
      currentFile: 0,
      totalFiles,
      currentBatch: 0,
      totalBatches,
      startedAt: new Date().toISOString(),
    };
    jobs.value.push(job);
    currentJobId.value = job.id;
    currentStatus.value = "Starting analysis...";
    return job;
  }

  function updateProgress(
    jobId: string,
    progress: {
      currentFile: number;
      currentBatch: number;
      currentFilename?: string;
      status?: string;
    },
  ) {
    const job = jobs.value.find((j) => j.id === jobId);
    if (job) {
      job.currentFile = progress.currentFile;
      job.currentBatch = progress.currentBatch;
      job.currentFilename = progress.currentFilename;
      if (progress.status) {
        currentStatus.value = progress.status;
      }
    }
  }

  function handleWebSocketProgress(data: {
    job_id: string;
    current_file: number;
    total_files: number;
    current_batch: number;
    total_batches: number;
    current_filename?: string;
    status: string;
  }) {
    const job = jobs.value.find((j) => j.id === data.job_id);
    if (job) {
      job.currentFile = data.current_file;
      job.totalFiles = data.total_files;
      job.currentBatch = data.current_batch;
      job.totalBatches = data.total_batches;
      job.currentFilename = data.current_filename;

      if (data.status === "completed") {
        job.status = "completed";
        job.completedAt = new Date().toISOString();
        // Don't set isAnalysisRunning=false here: let refresh() handle
        // aggregate completion for multi-site batches.
        currentStatus.value = `Job completed (${data.job_id.slice(0,8)}...)`;
      } else if (data.status === "failed") {
        job.status = "failed";
        // Don't kill polling here either; let refresh() decide globally.
        currentStatus.value = `Job failed (${data.job_id.slice(0,8)}...)`;
      } else {
        currentStatus.value = `Processing: ${data.current_filename || ""} (${data.current_file}/${data.total_files})`;
      }
    }
  }

  function completeJob(jobId: string) {
    const job = jobs.value.find((j) => j.id === jobId);
    if (job) {
      job.status = "completed";
      job.completedAt = new Date().toISOString();
      isAnalysisRunning.value = false;
      const msg = "Analysis completed";
      currentStatus.value = msg;
      appendLog(msg);
    }
  }

  function failJob(jobId: string, error: string) {
    const job = jobs.value.find((j) => j.id === jobId);
    if (job) {
      job.status = "failed";
      job.error = error;
      job.completedAt = new Date().toISOString();
      isAnalysisRunning.value = false;
      const msg = `Error: ${error}`;
      currentStatus.value = msg;
      appendLog(msg);
    }
  }

  function pauseJob(jobId: string) {
    const job = jobs.value.find((j) => j.id === jobId);
    if (job && job.status === "running") {
      job.status = "paused";
      const msg = "Paused";
      currentStatus.value = msg;
      appendLog(msg);
    }
  }

  function resumeJob(jobId: string) {
    const job = jobs.value.find((j) => j.id === jobId);
    if (job && job.status === "paused") {
      job.status = "running";
      const msg = "Resuming...";
      currentStatus.value = msg;
      appendLog(msg);
    }
  }

  async function cancelJob(jobId: string): Promise<boolean> {
    try {
      // Call backend cancel API
      await api.cancelBatch(jobId);

      const job = jobs.value.find((j) => j.id === jobId);
      if (job) {
        job.status = "cancelled";
        job.completedAt = new Date().toISOString();
      }

      isAnalysisRunning.value = false;
      const msg = "Cancelled";
      currentStatus.value = msg;
      appendLog(msg);
      stopPolling();

      return true;
    } catch (e) {
      console.error("Failed to cancel job:", e);
      // Still update local state even if API fails
      const job = jobs.value.find((j) => j.id === jobId);
      if (job) {
        job.status = "cancelled";
        job.completedAt = new Date().toISOString();
      }
      isAnalysisRunning.value = false;
      const errorMsg = "Cancelled (API error)";
      currentStatus.value = errorMsg;
      appendLog(errorMsg);
      stopPolling();
      return false;
    }
  }

  async function cancelCurrentJob(): Promise<boolean> {
    // Always stop polling and reset running state, even if no job exists.
    // This handles cases where API failed before job(s) were created.
    stopPolling();
    // Stop launching new sensitivity site jobs (if any).
    sensitivityQueue.value = [];
    sensitivityRunSiteIds.value = [];

    const jobIdsToCancel =
      activeJobIds.value.length > 0
        ? [...activeJobIds.value]
        : currentJobId.value
          ? [currentJobId.value]
          : [];

    if (jobIdsToCancel.length === 0) {
      console.warn("No current job(s) to cancel - resetting state");
      isAnalysisRunning.value = false;
      currentStatus.value = "Stopped";
      return true;
    }

    let allOk = true;
    for (const jobId of jobIdsToCancel) {
      const job = jobs.value.find((j) => j.id === jobId);
      try {
        // Do not call cancel endpoints for jobs already in a terminal state.
        if (!job || !_isTerminalStatus(job.status)) {
          if (job?.type === "sensitivity") {
            await api.cancelSensitivityAnalysis(jobId);
          } else {
            await api.cancelBatch(jobId);
          }
        }
      } catch (e) {
        allOk = false;
        console.error("Failed to cancel job:", jobId, e);
      }
      if (job) {
        job.status = "cancelled";
        job.completedAt = new Date().toISOString();
      }
    }

    isAnalysisRunning.value = false;
    activeJobIds.value = [];
    sensitivityProjectId.value = null;
    const msg = allOk ? "Cancelled" : "Cancelled (API error)";
    currentStatus.value = msg;
    appendLog(msg);
    return allOk;
  }

  // Polling interval reference
  let pollingInterval: ReturnType<typeof setInterval> | null = null;
  let pollingStartTime: number | null = null;
  let lastLoggedFile = 0; // Track last logged file for periodic updates
  let _completionLogged = false; // Dedup guard: prevent repeated completion messages
  const POLLING_WARN_MS = 30 * 60 * 1000; // Warning threshold (do not stop jobs)

  async function refresh() {
    // Only poll if we have running jobs
    if (activeJobIds.value.length === 0 && !currentJobId.value) return;
    if (!isAnalysisRunning.value) return;

    // SAFETY: Avoid silently wedging the UI on long runs; warn but do not stop jobs.
    if (pollingStartTime && Date.now() - pollingStartTime > POLLING_WARN_MS) {
      console.warn("[JobsStore] Long-running analysis detected (polling warning)");
      appendLog(
        "Warning: analysis is taking a long time. If progress is stuck, use STOP to cancel.",
      );
      pollingStartTime = Date.now(); // Prevent repeated warnings
    }

    // Get jobs to poll - either activeJobIds or fallback to currentJobId
    const jobIdsToCheck = activeJobIds.value.length > 0 
      ? activeJobIds.value 
      : (currentJobId.value ? [currentJobId.value] : []);
    
    if (jobIdsToCheck.length === 0) return;

    let allCompleted = true;
    let anyFailed = false;
    let anyCancelled = false;
    let totalProgress = 0;
    let totalFilesAllJobs = 0;
    let currentFilesAllJobs = 0;
    let currentSiteIndex = 0;
    let currentSiteName = "";
    let currentSiteFilename = "";
    let failedError = "";

    // Poll each active job
    for (let i = 0; i < jobIdsToCheck.length; i++) {
      const jobId = jobIdsToCheck[i];
      const job = jobs.value.find((j) => j.id === jobId);

      // Avoid unnecessary API calls for terminal jobs (also supports placeholder failure jobs).
      if (job && _isTerminalStatus(job.status)) {
        if (job.status === "failed") {
          anyFailed = true;
          failedError = job.error || "Unknown error";
          allCompleted = false;
        } else if (job.status === "cancelled") {
          anyCancelled = true;
          allCompleted = false;
        }
        currentFilesAllJobs += job.currentFile || 0;
        totalFilesAllJobs += job.totalFiles || 0;
        continue;
      }

      try {
        if (job?.type === "sensitivity") {
          const response = await api.getSensitivityProgress(jobId);
          if (response.data && job) {
            const data: any = response.data as any;
            job.currentFile = data.current_variant || 0;
            job.totalFiles = data.total_variants || 0;
            job.currentFilename = data.stage || data.method || "";

            const statusValue = String(data.status || "running").toLowerCase();
            if (statusValue === "completed") {
              job.status = "completed";
              job.completedAt = new Date().toISOString();
            } else if (statusValue === "failed") {
              job.status = "failed";
              job.error = data.error || "Unknown error";
              anyFailed = true;
              failedError = job.error || "Unknown error";
              allCompleted = false;
            } else if (statusValue === "cancelled") {
              job.status = "cancelled";
              job.completedAt = new Date().toISOString();
              anyCancelled = true;
              allCompleted = false;
            } else if (statusValue === "running") {
              allCompleted = false;
              currentSiteIndex = i + 1;
              currentSiteName = job.siteName || `Site ${i + 1}`;
              currentSiteFilename = job.currentFilename || "";
            } else if (statusValue === "pending") {
              allCompleted = false;
            }

            currentFilesAllJobs += job.currentFile;
            totalFilesAllJobs += job.totalFiles;
          }
        } else {
          const response = await api.getJobStatus(jobId);
          if (response.data) {
            const data = response.data;
            const jobRef = job || jobs.value.find((j) => j.id === jobId);

            if (jobRef) {
              const progress = data.progress || {};
              jobRef.currentFile = progress.current_file || 0;
              jobRef.totalFiles = progress.total_files || 0;
              jobRef.currentFilename = progress.current_filename || "";

              const statusValue = String(data.status || "").toLowerCase();

              if (statusValue === "completed") {
                jobRef.status = "completed";
                jobRef.completedAt = new Date().toISOString();
              } else if (statusValue === "failed") {
                jobRef.status = "failed";
                jobRef.error = data.error_message || data.error;
                anyFailed = true;
                failedError = jobRef.error || "Unknown error";
                allCompleted = false;
              } else if (statusValue === "cancelled") {
                jobRef.status = "cancelled";
                jobRef.completedAt = new Date().toISOString();
                anyCancelled = true;
                allCompleted = false;
              } else if (statusValue === "running") {
                allCompleted = false;
                currentSiteIndex = i + 1;
                currentSiteName = jobRef.siteName || `Site ${i + 1}`;
                currentSiteFilename = progress.current_filename || "";
              } else if (statusValue === "pending") {
                allCompleted = false;
              }

              currentFilesAllJobs += jobRef.currentFile;
              totalFilesAllJobs += jobRef.totalFiles;
            }
          } else if (response.error) {
            console.error(`Job ${jobId} status error:`, response.error);
          }
        }
      } catch (e) {
        console.error(`Failed to refresh job ${jobId}:`, e);
      }
    }

    // If this is a scheduled sensitivity run, keep launching new site jobs up to the cap.
    if (sensitivityQueue.value.length > 0 && !anyFailed && !anyCancelled) {
      allCompleted = false;
      await _startSensitivityJobsUpToLimit();
    }

    // Calculate overall progress
    if (totalFilesAllJobs > 0) {
      totalProgress = Math.round((currentFilesAllJobs / totalFilesAllJobs) * 100);
    }

    // Generate status message
    const totalSites =
      sensitivityRunSiteIds.value.length > 0
        ? sensitivityRunSiteIds.value.length
        : jobIdsToCheck.length;

    const unitLabel =
      sensitivityRunSiteIds.value.length > 0 ||
      jobIdsToCheck.some((id) => jobs.value.find((j) => j.id === id)?.type === "sensitivity")
        ? "variants"
        : "files";
    if (anyFailed) {
      currentStatus.value = `Error: ${failedError}`;
      appendLog(`Analysis FAILED: ${failedError}`);
      isAnalysisRunning.value = false;
      sensitivityQueue.value = [];
      sensitivityRunSiteIds.value = [];
      sensitivityProjectId.value = null;
      stopPolling();
    } else if (anyCancelled) {
      currentStatus.value = "Cancelled";
      appendLog("Analysis cancelled");
      isAnalysisRunning.value = false;
      sensitivityQueue.value = [];
      sensitivityRunSiteIds.value = [];
      sensitivityProjectId.value = null;
      stopPolling();
    } else if (allCompleted) {
      // Dedup guard: only fire completion logic once to avoid repeated log spam.
      if (_completionLogged) return;
      _completionLogged = true;

      const hasSensitivity = jobIdsToCheck.some(
        (id) => jobs.value.find((j) => j.id === id)?.type === "sensitivity",
      );
      if (hasSensitivity) {
        currentStatus.value = "Sensitivity completed!";
        appendLog(
          `All ${totalSites} site(s) completed successfully! Processed ${currentFilesAllJobs} ${unitLabel}.`,
        );
      } else {
        currentStatus.value = "Analysis completed! Loading results...";
        appendLog(
          `All ${totalSites} site(s) completed successfully! Processed ${currentFilesAllJobs} ${unitLabel}.`,
        );
      }
      isAnalysisRunning.value = false;
      stopPolling();
      sensitivityQueue.value = [];
      sensitivityRunSiteIds.value = [];
      sensitivityProjectId.value = null;

      // Refresh site statuses after analysis completes (updates file counts, status labels)
      try {
        const { useSitesStore } = await import("@/stores/sites");
        const sitesStore = useSitesStore();
        const projectsStore = useProjectsStore();
        if (projectsStore.currentProjectId) {
          await sitesStore.loadSitesForProject(projectsStore.currentProjectId);
        }
      } catch (e) {
        console.warn("[JobsStore] Failed to refresh sites after completion:", e);
      }

      // Load results only for normal batch jobs.
      if (!hasSensitivity && currentJobId.value) {
        // For multi-site batches, load aggregated project results
        const projectsStore = useProjectsStore();
        if (projectsStore.currentProjectId && activeJobIds.value.length > 1) {
          await loadProjectResults(projectsStore.currentProjectId);
        } else {
          await loadResultsData(currentJobId.value);
        }
        currentStatus.value = "Analysis completed!";
      }
    } else {
      // Still running
      if (totalSites > 1) {
        currentStatus.value = `[${currentSiteIndex}/${totalSites}] ${currentSiteName}: ${totalProgress}% (${currentFilesAllJobs}/${totalFilesAllJobs} ${unitLabel}) ${currentSiteFilename}`;
      } else {
        currentStatus.value = `Processing... ${totalProgress}% (${currentFilesAllJobs}/${totalFilesAllJobs} ${unitLabel}) ${currentSiteFilename}`;
      }
      // Log progress every 10 files
      if (currentFilesAllJobs > 0 && currentFilesAllJobs - lastLoggedFile >= 10) {
        appendLog(
          `Progress: ${currentFilesAllJobs}/${totalFilesAllJobs} ${unitLabel} (${totalProgress}%)`,
        );
        lastLoggedFile = currentFilesAllJobs;
      }
    }
  }


  function startPolling() {
    if (pollingInterval) return;
    pollingStartTime = Date.now(); // Track when polling started for timeout
    lastLoggedFile = 0; // Reset progress log tracker
    _completionLogged = false; // Reset dedup guard for new run
    pollingInterval = setInterval(refresh, 2000); // Poll every 2 seconds
  }

  function stopPolling() {
    if (pollingInterval) {
      clearInterval(pollingInterval);
      pollingInterval = null;
    }
  }

  // Load results data from a completed job
  async function loadResultsData(jobId: string) {
    try {
      const response = await api.getResultsData(jobId, 200);
      if (response.data) {
        resultsData.value = response.data.data;
        resultsColumns.value = response.data.columns;
        resultsRowCount.value = response.data.row_count;
        const preview =
          (response.data as any).preview_row_count ?? (response.data.data?.length ?? 0);
        const total = response.data.row_count ?? preview;
        console.log(`Loaded results preview: ${preview}/${total} rows`);
      }
    } catch (e) {
      console.error("Failed to load results data:", e);
    }
  }

  // Load aggregated results for the entire project
  async function loadProjectResults(projectId: string) {
    try {
      const response = await api.getProjectResults(projectId, 200);
      if (response.data) {
        resultsData.value = response.data.data;
        resultsColumns.value = response.data.columns;
        resultsRowCount.value = response.data.row_count;
        const preview = response.data.data?.length ?? 0;
        const total = response.data.row_count ?? preview;
        console.log(`Loaded project results preview: ${preview}/${total} rows`);
      } else {
        // Graceful fallback for 404 (no results yet)
        console.log("No project results found (yet).");
      }
    } catch (e) {
      // Don't set global error status for this, just log
      console.warn("Failed to load project results (might be empty):", e);
    }
  }

  /**
   * Clear all project-related jobs data.
   * Called when switching to a new project.
   */
  function clearProjectData() {
    console.log("[JobsStore] Clearing project data...");
    jobs.value = [];
    currentJobId.value = null;
    currentStatus.value = "idle";
    isAnalysisRunning.value = false;
    resultsData.value = [];
    resultsColumns.value = [];
    resultsRowCount.value = 0;
    executionLog.value = [];
    pollingStartTime = null;
    sensitivityQueue.value = [];
    sensitivityRunSiteIds.value = [];
    sensitivityProjectId.value = null;

    // Stop any active polling
    stopPolling();
  }

  /**
   * Force reset all running state.
   * Use this to recover from a stuck state.
   */
  function forceReset() {
    console.log("[JobsStore] Force resetting all state...");
    stopPolling();
    isAnalysisRunning.value = false;
    currentJobId.value = null;
    activeJobIds.value = [];  // Clear multi-site job tracking
    currentStatus.value = "Reset complete - ready";
    pollingStartTime = null;
    sensitivityQueue.value = [];
    sensitivityRunSiteIds.value = [];
    sensitivityProjectId.value = null;
  }

  // Register store globally for project isolation
  const storeExport = {
    // State
    jobs,
    currentJobId,
    activeJobIds,  // Multi-site job tracking
    currentStatus,
    isAnalysisRunning,
    resultsData,
    resultsColumns,
    resultsRowCount,
    executionLog,
    // Computed
    currentJob,
    isRunning,
    totalFiles,
    // Actions
    runAnalysis,
    runBatchAnalysis,
    runSensitivityBatch,
    startJob,
    updateProgress,
    handleWebSocketProgress,
    completeJob,
    failJob,
    pauseJob,
    resumeJob,
    cancelJob,
    cancelCurrentJob,
    refresh,
    startPolling,
    stopPolling,
    loadResultsData,
    loadProjectResults,
    appendLog,
    clearLog,
    clearProjectData,
    forceReset, // NEW: Recovery from stuck state
  };

  // Register globally for project isolation
  (window as any).__jobsStore = storeExport;

  return storeExport;
});
