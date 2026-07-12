/**
 * Tethys API REST Client
 * Connects to the FastAPI sidecar backend
 */

import { API_BASE_URL } from './connection';

export interface ApiResponse<T> {
  data?: T;
  error?: string;
  status: number;
}

export type ClearScope = "calculation" | "sensitivity" | "all";

class TethysApiClient {
  private baseUrl: string;
  private originUrl: string;

  constructor(baseUrl: string = API_BASE_URL) {
    // Normalize trailing slash so URL joining is predictable.
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    // Most endpoints live under /api, but /health does not.
    this.originUrl = this.baseUrl.endsWith("/api")
      ? this.baseUrl.slice(0, -4)
      : this.baseUrl;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {},
    requestOptions: { timeoutMs?: number; baseUrlOverride?: string } = {},
  ): Promise<ApiResponse<T>> {
    try {
      const timeoutMs = requestOptions.timeoutMs ?? 30_000;
      const baseUrl = requestOptions.baseUrlOverride ?? this.baseUrl;

      // AbortController for timeouts (prevents UI getting stuck on hanging fetch).
      const controller = new AbortController();
      if (options.signal) {
        if (options.signal.aborted) {
          controller.abort();
        } else {
          options.signal.addEventListener("abort", () => controller.abort(), {
            once: true,
          });
        }
      }
      const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);

      const response = await fetch(`${baseUrl}${endpoint}`, {
        headers: {
          "Content-Type": "application/json",
          ...options.headers,
        },
        signal: controller.signal,
        ...options,
      });

      window.clearTimeout(timeoutId);

      const rawText = await response.text();
      const contentType = response.headers.get("content-type") || "";

      let data: any = undefined;
      if (rawText) {
        // Prefer JSON when response advertises it, but fall back to text to avoid throwing.
        if (contentType.includes("application/json")) {
          try {
            data = JSON.parse(rawText);
          } catch {
            data = rawText;
          }
        } else {
          // Some endpoints (or proxies) may return plain text on errors.
          try {
            data = JSON.parse(rawText);
          } catch {
            data = rawText;
          }
        }
      }

      return {
        data: response.ok ? data : undefined,
        error: !response.ok
          ? typeof data === "object" && data && "detail" in data
            ? (data as any).detail
            : typeof data === "string"
              ? data
              : "Request failed"
          : undefined,
        status: response.status,
      };
    } catch (error) {
      const msg =
        error instanceof Error && error.name === "AbortError"
          ? "Request timed out"
          : error instanceof Error
            ? error.message
            : "Network error";
      return {
        error: msg,
        status: 0,
      };
    }
  }

  // Health check
  async health(): Promise<ApiResponse<{ status: string; service: string }>> {
    return this.request(
      "/health",
      {},
      { timeoutMs: 2_000, baseUrlOverride: this.originUrl },
    );
  }

  // Configuration endpoints
  async getConfigSchema(): Promise<ApiResponse<any>> {
    return this.request("/config/schema");
  }

  async getPresets(projectId?: string): Promise<ApiResponse<any[]>> {
    const params = projectId ? `?project_id=${projectId}` : "";
    return this.request(`/config/presets${params}`);
  }

  async getPreset(name: string, projectId?: string): Promise<ApiResponse<any>> {
    const params = projectId ? `?project_id=${projectId}` : "";
    return this.request(`/config/presets/${name}${params}`);
  }

  async savePreset(
    name: string,
    data: {
      display_name: string;
      description: string;
      config: any;
      category: "user" | "project";
    },
    projectId?: string,
  ): Promise<ApiResponse<any>> {
    const params = projectId ? `?project_id=${projectId}` : "";
    return this.request(`/config/presets/${name}${params}`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  async deletePreset(
    name: string,
    category: "user" | "project",
    projectId?: string,
  ): Promise<ApiResponse<void>> {
    const params = new URLSearchParams({ category });
    if (projectId) params.set("project_id", projectId);
    return this.request(`/config/presets/${name}?${params}`, {
      method: "DELETE",
    });
  }

  async validateConfig(
    config: any,
  ): Promise<ApiResponse<{ valid: boolean; errors?: string[] }>> {
    return this.request("/config/validate", {
      method: "POST",
      body: JSON.stringify(config),
    });
  }

  // Analysis endpoints
  async startAnalysis(request: {
    config: any;
    input_dir: string;
    output_dir: string;
    project_id?: string;
  }): Promise<
    ApiResponse<{
      job_id: string;
      status?: string;
      progress?: any;
      error_message?: string;
    }>
  > {
    // Use the unified batch endpoint so polling/cancel works consistently.
    return this.request("/batch/start", {
      method: "POST",
      body: JSON.stringify(request),
    });
  }

  async getJobStatus(jobId: string): Promise<ApiResponse<any>> {
    // Use batch status endpoint since most jobs are created via batch API
    return this.request(`/batch/status/${jobId}`);
  }

  async getBatchStatus(jobId: string): Promise<ApiResponse<any>> {
    return this.request(`/batch/status/${jobId}`);
  }

  async getJobList(): Promise<ApiResponse<any[]>> {
    return this.request("/batch/list");
  }

  async getResultsData(
    jobId: string,
    limit: number = 200,
  ): Promise<
    ApiResponse<{
      job_id: string;
      data: any[];
      columns: string[];
      row_count: number;
      preview_row_count?: number;
      truncated?: boolean;
      limit?: number;
      output_dir: string;
    }>
  > {
    // Results payload can be large; allow a longer timeout.
    const params = new URLSearchParams();
    params.set("limit", String(limit));
    return this.request(
      `/batch/results/${jobId}/data?${params}`,
      {},
      { timeoutMs: 120_000 },
    );
  }

  async cancelJob(jobId: string): Promise<ApiResponse<void>> {
    return this.request(`/batch/cancel/${jobId}`, {
      method: "POST",
    });
  }

  // Site endpoints - ALL require project_id
  async getSites(projectId: string): Promise<ApiResponse<any[]>> {
    return this.request(`/sites?project_id=${encodeURIComponent(projectId)}`);
  }

  async createSite(site: any, projectId: string): Promise<ApiResponse<any>> {
    return this.request(`/sites?project_id=${encodeURIComponent(projectId)}`, {
      method: "POST",
      body: JSON.stringify(site),
    });
  }

  async importSitesBatch(
    fileContent: string,
    fileType: "csv" | "xlsx" = "csv",
    projectId?: string,
  ): Promise<
    ApiResponse<{
      imported: number;
      sites: { id: string; name: string }[];
      message: string;
    }>
  > {
    return this.request("/sites/import-batch", {
      method: "POST",
      body: JSON.stringify({
        file_content: fileContent,
        file_type: fileType,
        project_id: projectId,
      }),
    });
  }

  async importProjectResults(
    projectId: string,
    file: File,
  ): Promise<ApiResponse<any>> {
    const formData = new FormData();
    formData.append("file", file);

    // Using raw fetch for FormData to let browser set Content-Type with boundary
    const token = localStorage.getItem("token");
    const headers: Record<string, string> = {};
    if (token) headers["Authorization"] = `Bearer ${token}`;

    const response = await fetch(
      `${this.baseUrl}/projects/${projectId}/results/import`,
      {
        method: "POST",
        headers,
        body: formData,
      },
    );

    const data = await response.json();
    return {
      data,
      status: response.status,
    };
  }

  async updateSite(siteId: string, updates: any): Promise<ApiResponse<any>> {
    return this.request(`/sites/${siteId}`, {
      method: "PUT",
      body: JSON.stringify(updates),
    });
  }

  async exportResultsWithMetadata(
    projectId: string,
    format: "xlsx" | "pkl" = "xlsx",
  ): Promise<
    ApiResponse<{
      message: string;
      path: string;
      format: string;
      site_count: number;
      row_count: number;
      columns: string[];
    }>
  > {
    return this.request(
      `/projects/${projectId}/results/export?format=${format}`,
      {
        method: "POST",
      },
    );
  }

  async deleteSite(siteId: string): Promise<ApiResponse<void>> {
    return this.request(`/sites/${siteId}`, {
      method: "DELETE",
    });
  }

  async scanSite(siteId: string): Promise<ApiResponse<any>> {
    return this.request(`/sites/${siteId}/scan`, {
      method: "POST",
    });
  }

  // Check checkpoint status for multiple sites before starting analysis
  async checkSitesCheckpoints(
    siteIds: string[],
    projectId?: string,
  ): Promise<
    ApiResponse<{
      checkpoints: Array<{
        site_id: string;
        site_name?: string;
        exists: boolean;
        processed_files_count?: number;
        last_batch_num?: number;
        error?: string;
      }>;
      any_exists: boolean;
    }>
  > {
    return this.request("/sites/checkpoints/batch", {
      method: "POST",
      body: JSON.stringify({
        site_ids: siteIds,
        project_id: projectId,
      }),
    });
  }

  async updateSiteConfig(
    siteId: string,
    config: any,
  ): Promise<ApiResponse<any>> {
    return this.request(`/sites/${siteId}/config`, {
      method: "PUT",
      body: JSON.stringify(config),
    });
  }

  async clearSiteOutputs(siteId: string, scope: ClearScope = "all"): Promise<
    ApiResponse<{
      site_id: string;
      scope?: ClearScope;
      files_removed: number;
      dirs_removed: number;
      errors?: string[] | null;
      message: string;
    }>
  > {
    const query = `?scope=${encodeURIComponent(scope)}`;
    return this.request(`/sites/${siteId}/clear-outputs${query}`, {
      method: "POST",
    });
  }

  async clearOutputsBatch(siteIds: string[], scope: ClearScope = "all"): Promise<
    ApiResponse<{
      scope?: ClearScope;
      sites_processed: number;
      total_files_removed: number;
      total_dirs_removed: number;
      errors?: string[] | null;
      message: string;
    }>
  > {
    return this.request("/sites/clear-outputs-batch", {
      method: "POST",
      body: JSON.stringify({
        site_ids: siteIds,
        scope,
      }),
    });
  }

  async getSiteResults(siteId: string): Promise<
    ApiResponse<{
      site_id: string;
      site_name: string;
      data: any[];
      columns: string[];
      row_count: number;
    }>
  > {
    return this.request(`/sites/${siteId}/results`);
  }

  async getResultsBatch(siteIds: string[]): Promise<
    ApiResponse<{
      sites: { site_id: string; site_name: string; row_count: number }[];
      data: any[];
      columns: string[];
      total_rows: number;
    }>
  > {
    return this.request("/sites/results-batch", {
      method: "POST",
      body: JSON.stringify(siteIds),
    });
  }

  // Checkpoint management endpoints
  async getSiteCheckpoint(siteId: string): Promise<
    ApiResponse<{
      exists: boolean;
      site_id: string;
      output_dir?: string;
      processed_files_count?: number;
      last_batch_num?: number;
      completed_batches?: number[];
      version?: number;
      error?: string;
    }>
  > {
    return this.request(`/sites/${siteId}/checkpoint`);
  }

  async resetSiteCheckpoint(siteId: string): Promise<
    ApiResponse<{
      site_id: string;
      message: string;
      checkpoint_file: string;
    }>
  > {
    return this.request(`/sites/${siteId}/checkpoint/reset`, {
      method: "POST",
    });
  }

  async validateSiteCheckpoint(siteId: string): Promise<
    ApiResponse<{
      valid: boolean;
      exists: boolean;
      error?: string;
      processed_files_count?: number;
      completed_batches?: number;
      batch_files_on_disk?: number;
      version?: number;
      consistent?: boolean;
    }>
  > {
    return this.request(`/sites/${siteId}/checkpoint/validate`);
  }

  async getProjectResults(
    projectId: string,
    limit: number = 200,
  ): Promise<
    ApiResponse<{
      project_id: string;
      project_name: string;
      data: any[];
      columns: string[];
      row_count: number;
      truncated?: boolean;
      limit?: number;
      files: { path: string; site: string; rows: number }[];
    }>
  > {
    const params = new URLSearchParams();
    params.set("limit", String(limit));
    return this.request(`/projects/${projectId}/results?${params}`);
  }

  async getSiteByLocation(
    lat: number,
    lon: number,
    tolerance?: number,
  ): Promise<ApiResponse<any>> {
    const params = new URLSearchParams({
      lat: lat.toString(),
      lon: lon.toString(),
    });
    if (tolerance !== undefined) params.set("tolerance", tolerance.toString());
    return this.request(`/sites/by-location/search?${params}`);
  }

  // Batch endpoints
  async startMultiSiteBatch(
    siteIds: string[],
    baseConfig: any,
    outputDir: string,
    projectId?: string,
  ): Promise<ApiResponse<any>> {
    return this.request("/batch/start-multi-site", {
      method: "POST",
      body: JSON.stringify({
        site_ids: siteIds,
        base_config: baseConfig,
        output_dir: outputDir,
        project_id: projectId,
      }),
    });
  }

  async pauseBatch(jobId: string): Promise<ApiResponse<void>> {
    return this.request(`/batch/pause/${jobId}`, {
      method: "POST",
    });
  }

  async resumeBatch(jobId: string): Promise<ApiResponse<void>> {
    return this.request(`/batch/resume/${jobId}`, {
      method: "POST",
    });
  }

  async cancelBatch(
    jobId: string,
  ): Promise<ApiResponse<{ message: string; job_id: string }>> {
    return this.request(`/batch/cancel/${jobId}`, {
      method: "POST",
    });
  }

  // Preview endpoints
  async getSpectrogram(audioPath: string): Promise<ApiResponse<string>> {
    return this.request("/preview/spectrogram", {
      method: "POST",
      body: JSON.stringify({ audio_path: audioPath }),
    });
  }

  async getHTPreview(audioPath: string): Promise<ApiResponse<any>> {
    return this.request("/preview/ht-metrics", {
      method: "POST",
      body: JSON.stringify({ audio_path: audioPath }),
    });
  }

  // System endpoints
  async getSystemInfo(): Promise<ApiResponse<any>> {
    return this.request("/system/info");
  }

  async getGpuStatus(): Promise<ApiResponse<any>> {
    return this.request("/system/gpu");
  }

  // =========================================================================
  // Project endpoints
  // =========================================================================

  async getProjects(): Promise<ApiResponse<any[]>> {
    return this.request("/projects");
  }

  async createProject(data: {
    name: string;
    project_dir: string;
    audio_dir?: string;
    output_dir?: string;
    config?: any;
    preset_base?: string;
  }): Promise<ApiResponse<any>> {
    return this.request("/projects", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  async getProject(projectId: string): Promise<ApiResponse<any>> {
    return this.request(`/projects/${projectId}`);
  }

  async updateProject(
    projectId: string,
    updates: any,
  ): Promise<ApiResponse<any>> {
    return this.request(`/projects/${projectId}`, {
      method: "PUT",
      body: JSON.stringify(updates),
    });
  }

  async deleteProject(
    projectId: string,
    deleteFiles: boolean = false,
  ): Promise<ApiResponse<void>> {
    const queryParams = deleteFiles ? "?delete_files=true" : "";
    return this.request(`/projects/${projectId}${queryParams}`, {
      method: "DELETE",
    });
  }

  async saveProjectConfig(
    projectId: string,
    config: any,
  ): Promise<ApiResponse<any>> {
    return this.request(`/projects/${projectId}/save-config`, {
      method: "POST",
      body: JSON.stringify(config),
    });
  }

  async validateProjectPaths(projectId: string): Promise<ApiResponse<any>> {
    return this.request(`/projects/${projectId}/validate-paths`, {
      method: "POST",
    });
  }

  async addAudioSource(
    projectId: string,
    path: string,
  ): Promise<ApiResponse<any>> {
    const queryParams = `?path=${encodeURIComponent(path)}`;
    return this.request(`/projects/${projectId}/sources${queryParams}`, {
      method: "POST",
    });
  }

  async removeAudioSource(
    projectId: string,
    path: string,
  ): Promise<ApiResponse<any>> {
    const queryParams = `?path=${encodeURIComponent(path)}`;
    return this.request(`/projects/${projectId}/sources${queryParams}`, {
      method: "DELETE",
    });
  }

  async importProject(projectDir: string): Promise<ApiResponse<any>> {
    const queryParams = `?project_dir=${encodeURIComponent(projectDir)}`;
    return this.request(`/projects/import${queryParams}`, {
      method: "POST",
    });
  }

  // =========================================================================
  // Run History endpoints (Site-Granular Output)
  // =========================================================================

  async getSiteRunHistory(
    siteId: string,
    projectId?: string,
    limit: number = 10,
  ): Promise<
    ApiResponse<{
      site_id: string;
      project_id?: string;
      total_runs: number;
      runs: Array<{
        timestamp: string;
        run_id: string;
        config_hash?: string;
        code_version?: string;
        config_file: string;
      }>;
    }>
  > {
    const params = new URLSearchParams();
    if (projectId) params.set("project_id", projectId);
    params.set("limit", limit.toString());
    return this.request(`/analysis/sites/${siteId}/runs?${params}`);
  }

  async getRunResults(
    siteId: string,
    runId: string,
    projectId?: string,
    limit: number = 200,
  ): Promise<
    ApiResponse<{
      run_id: string;
      site_id: string;
      data: any[];
      format: string;
      row_count: number;
      preview_row_count?: number;
      truncated?: boolean;
      limit?: number;
    }>
  > {
    const params = new URLSearchParams();
    if (projectId) params.set("project_id", projectId);
    params.set("limit", String(limit));
    return this.request(
      `/analysis/sites/${siteId}/runs/${runId}/results?${params}`,
    );
  }

  async getRunConfig(
    siteId: string,
    runId: string,
    projectId?: string,
  ): Promise<
    ApiResponse<{
      run_id: string;
      site_id: string;
      timestamp: string;
      config_hash?: string;
      code_version?: string;
      config: any;
    }>
  > {
    const params = new URLSearchParams();
    if (projectId) params.set("project_id", projectId);
    return this.request(
      `/analysis/sites/${siteId}/runs/${runId}/config?${params}`,
    );
  }

  // =========================================================================
  // Sensitivity Analysis endpoints
  // =========================================================================

  /**
   * Run sensitivity analysis with specified method
   * @param config - Analysis configuration
   * @param inputDir - Audio input directory (can be relative if projectId provided)
   * @param outputDir - Output directory for results (can be relative if projectId provided)
   * @param method - Analysis method (grid, sobol, morris, bayesian)
   * @param siteId - Optional site ID for site-level analysis
   * @param projectId - Optional project ID for relative path resolution
   */
  async runSensitivityAnalysis(
    config: any,
    inputDir: string,
    outputDir: string,
    method?: string,
    siteId?: string,
    projectId?: string,
  ): Promise<ApiResponse<{ job_id: string }>> {
    return this.request("/analysis/sensitivity/run", {
      method: "POST",
      body: JSON.stringify({
        config,
        input_dir: inputDir,
        output_dir: outputDir,
        method: method || "grid",
        site_id: siteId,
        project_id: projectId,
      }),
    });
  }

  /**
   * Get sensitivity analysis results
   */
  async getSensitivityResults(
    jobId: string,
    limit: number = 2000,
  ): Promise<
    ApiResponse<{
      job_id: string;
      method?: string;
      summary: any[];
      categories: any[];
      completed_at: string;
      total_variants?: number;
      limit?: number;
      truncated?: boolean;
    }>
  > {
    const params = new URLSearchParams();
    params.set("limit", String(limit));
    return this.request(`/analysis/sensitivity/results/${jobId}?${params}`);
  }

  /**
   * Cancel a running sensitivity analysis job
   */
  async cancelSensitivityAnalysis(jobId: string): Promise<ApiResponse<void>> {
    return this.request(`/analysis/sensitivity/cancel/${jobId}`, {
      method: "POST",
    });
  }

  /**
   * Get progress of a running sensitivity analysis
   */
  async getSensitivityProgress(jobId: string): Promise<
    ApiResponse<{
      progress: number;
      current_variant: number;
      total_variants: number;
      elapsed_seconds: number;
      estimated_remaining_seconds: number;
      status?: "running" | "completed" | "failed" | "cancelled";
      error?: string;
      method?: string;
    }>
  > {
    return this.request(`/analysis/sensitivity/progress/${jobId}`);
  }

  /**
   * Get sensitivity checkpoint status for a site
   */
  async getSensitivityCheckpoint(
    siteId: string,
    projectId?: string,
  ): Promise<
    ApiResponse<{
      exists: boolean;
      site_id: string;
      output_dir?: string;
      checkpoint_file?: string;
      completed_count?: number;
      total_evals?: number;
      start_time?: string;
      results_file?: string;
      error?: string;
    }>
  > {
    const params = new URLSearchParams();
    if (projectId) params.append("project_id", projectId);
    const queryString = params.toString();
    return this.request(
      `/analysis/sensitivity/checkpoint/${siteId}${queryString ? `?${queryString}` : ""}`,
    );
  }

  /**
   * Reset sensitivity checkpoint for a site
   */
  async resetSensitivityCheckpoint(
    siteId: string,
    projectId?: string,
  ): Promise<
    ApiResponse<{
      message: string;
      site_id: string;
      checkpoint_file?: string;
    }>
  > {
    const params = new URLSearchParams();
    if (projectId) params.append("project_id", projectId);
    const queryString = params.toString();
    return this.request(
      `/analysis/sensitivity/checkpoint/${siteId}/reset${queryString ? `?${queryString}` : ""}`,
      { method: "POST" },
    );
  }

  /**
   * Validate sensitivity checkpoint integrity
   */
  async validateSensitivityCheckpoint(
    siteId: string,
    projectId?: string,
  ): Promise<
    ApiResponse<{
      valid: boolean;
      exists: boolean;
      consistent?: boolean;
      checkpoint_count?: number;
      results_count?: number;
      site_id: string;
      error?: string;
    }>
  > {
    const params = new URLSearchParams();
    if (projectId) params.append("project_id", projectId);
    const queryString = params.toString();
    return this.request(
      `/analysis/sensitivity/checkpoint/${siteId}/validate${queryString ? `?${queryString}` : ""}`,
    );
  }

  /**
   * Get sensitivity analysis dashboard summary
   */
  async getSensitivityDashboard(jobId: string): Promise<
    ApiResponse<{
      summary_stats: any;
      stability_rating: string;
      top_sensitive_params: { param: string; sensitivity: number }[];
      recommendations: string[];
    }>
  > {
    return this.request(`/analysis/sensitivity/dashboard/${jobId}`);
  }

  /**
   * Export sensitivity analysis report
   */
  async exportSensitivityReport(
    jobId: string,
    format: "markdown" | "html" | "latex" = "markdown",
  ): Promise<ApiResponse<{ download_url: string; filename: string }>> {
    return this.request(`/analysis/sensitivity/report/${jobId}`, {
      method: "POST",
      body: JSON.stringify({ format }),
    });
  }

  // =========================================================================
  // Filesystem endpoints
  // =========================================================================

  async validatePath(path: string): Promise<
    ApiResponse<{
      path: string;
      exists: boolean;
      is_file: boolean;
      is_directory: boolean;
      is_readable: boolean;
      is_writable: boolean;
      parent_exists: boolean;
    }>
  > {
    return this.request("/filesystem/validate-path", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
  }

  async listDirectory(
    path: string,
    options?: {
      extensions?: string[];
      recursive?: boolean;
    },
  ): Promise<ApiResponse<any>> {
    return this.request("/filesystem/list-dir", {
      method: "POST",
      body: JSON.stringify({ path, ...options }),
    });
  }

  async listAudioFiles(path: string): Promise<ApiResponse<any>> {
    return this.request("/filesystem/list-audio-files", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
  }

  async createDirectory(path: string): Promise<ApiResponse<any>> {
    return this.request("/filesystem/create-dir", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
  }

  async browseFolder(
    initialPath?: string,
    title?: string,
  ): Promise<ApiResponse<{ selected: boolean; path: string | null }>> {
    return this.request("/filesystem/browse-folder", {
      method: "POST",
      body: JSON.stringify({
        initial_path: initialPath,
        title: title || "Select Folder",
      }),
    });
  }

  /**
   * Open a folder in the system file explorer.
   * Works on Windows (explorer.exe), macOS (open), and Linux (xdg-open).
   */
  async openFolderInExplorer(
    path: string,
  ): Promise<ApiResponse<{ success: boolean; path: string; message: string }>> {
    return this.request("/filesystem/open-folder", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
  }
}

// Export singleton instance
export const api = new TethysApiClient();
export default api;
