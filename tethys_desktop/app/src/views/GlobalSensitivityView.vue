<template>
  <div class="global-sensitivity-view">
    <div class="view-header">
      <h1>Global Sensitivity Analysis</h1>
      <p class="view-subtitle">Direct Sobol and Morris global sensitivity methods</p>
    </div>

    <!-- Method Selection -->
    <div class="method-tabs">
      <button
        class="method-tab"
        :class="{ active: selectedMethod === 'sobol' }"
        @click="selectedMethod = 'sobol'"
      >
        <span class="method-icon">S</span>
        Sobol Indices
      </button>
      <button
        class="method-tab"
        :class="{ active: selectedMethod === 'morris' }"
        @click="selectedMethod = 'morris'"
      >
        <span class="method-icon">M</span>
        Morris Screening
      </button>
    </div>

    <!-- Quick Config -->
    <div class="quick-config">
      <h3>Analysis Configuration</h3>
      
      <div class="config-grid">
        <div class="setting-item">
          <label>Input Directory</label>
          <input type="text" v-model="inputDir" />
        </div>
        
        <div class="setting-item">
          <label>Output Directory</label>
          <input type="text" v-model="outputDir" />
        </div>
        
        <div class="setting-item">
          <label>Target Metric</label>
          <select v-model="targetMetric">
            <option value="T_event_density">T_event_density</option>
            <option value="H_F5_raw">H_F5_raw</option>
            <option value="NDSI">NDSI</option>
            <option value="ACI">ACI</option>
          </select>
        </div>
      </div>

      <!-- Sobol Config -->
      <template v-if="selectedMethod === 'sobol'">
        <h4>Sobol Parameters</h4>
        <div class="config-grid">
          <div class="setting-item">
            <label>Sample Size (N)</label>
            <input type="number" v-model.number="sobolConfig.n_samples" min="100" />
          </div>
          <div class="setting-item">
            <label>Second Order Terms</label>
            <input type="checkbox" v-model="sobolConfig.calc_second_order" />
          </div>
          <div class="setting-item">
            <label>Random Seed</label>
            <input type="number" v-model.number="sobolConfig.seed" />
          </div>
        </div>
      </template>

      <!-- Morris Config -->
      <template v-if="selectedMethod === 'morris'">
        <h4>Morris Parameters</h4>
        <div class="config-grid">
          <div class="setting-item">
            <label>Number of Trajectories</label>
            <input type="number" v-model.number="morrisConfig.n_trajectories" min="10" />
          </div>
          <div class="setting-item">
            <label>Grid Levels</label>
            <input type="number" v-model.number="morrisConfig.num_levels" min="2" />
          </div>
          <div class="setting-item">
            <label>Random Seed</label>
            <input type="number" v-model.number="morrisConfig.seed" />
          </div>
        </div>
      </template>

      <button
        class="run-btn"
        :disabled="isRunning"
        @click="runAnalysis"
      >
        {{ isRunning ? 'Running...' : 'Run Global Sensitivity' }}
      </button>
    </div>

    <!-- Progress -->
    <div v-if="isRunning" class="progress-container">
      <div class="progress-bar">
        <div class="progress-fill" :style="{ width: progressPercent + '%' }"></div>
      </div>
      <div class="progress-info">
        <span>{{ currentVariant }} / {{ totalVariants }} iterations</span>
        <span>{{ progressPercent.toFixed(1) }}%</span>
      </div>
    </div>

    <!-- Results -->
    <div v-if="results" class="results-section">
      <!-- Sobol Results -->
      <template v-if="selectedMethod === 'sobol' && sobolResults">
        <div class="result-card">
          <h3>Sobol Sensitivity Indices</h3>
          
          <div class="indices-section">
            <h4>First-order Effects (S1)</h4>
            <div class="bar-chart">
              <div
                v-for="item in sobolResults.s1"
                :key="item.param"
                class="bar-item"
              >
                <span class="bar-label">{{ item.param }}</span>
                <div class="bar-track">
                  <div
                    class="bar-fill"
                    :style="{ width: (item.value * 100) + '%' }"
                  ></div>
                </div>
                <span class="bar-value">{{ item.value.toFixed(4) }}</span>
              </div>
            </div>
          </div>

          <div class="indices-section">
            <h4>Total-order Effects (ST)</h4>
            <div class="bar-chart">
              <div
                v-for="item in sobolResults.st"
                :key="item.param"
                class="bar-item"
              >
                <span class="bar-label">{{ item.param }}</span>
                <div class="bar-track">
                  <div
                    class="bar-fill st-fill"
                    :style="{ width: (item.value * 100) + '%' }"
                  ></div>
                </div>
                <span class="bar-value">{{ item.value.toFixed(4) }}</span>
              </div>
            </div>
          </div>
        </div>
      </template>

      <!-- Morris Results -->
      <template v-if="selectedMethod === 'morris' && morrisResults">
        <div class="result-card">
          <h3>Morris Elementary Effects</h3>
          
          <div class="morris-interpretation">
            <div class="quadrant high-nonlinear">
              <span class="quadrant-label">High mu*, High sigma</span>
              <span class="quadrant-desc">Nonlinear/Interaction effects</span>
            </div>
            <div class="quadrant linear">
              <span class="quadrant-label">High mu*, Low sigma</span>
              <span class="quadrant-desc">Linear effects</span>
            </div>
            <div class="quadrant negligible">
              <span class="quadrant-label">Low mu*, Any sigma</span>
              <span class="quadrant-desc">Negligible effects</span>
            </div>
          </div>

          <div class="morris-scatter">
            <div
              v-for="item in morrisResults"
              :key="item.param"
              class="scatter-point"
              :style="{
                left: (item.mu_star_norm * 90 + 5) + '%',
                bottom: (item.sigma_norm * 80 + 10) + '%'
              }"
              :title="`${item.param}: mu*=${item.mu_star.toFixed(4)}, sigma=${item.sigma.toFixed(4)}`"
            >
              <span class="point-label">{{ item.param }}</span>
            </div>
            <div class="axis-label x-axis">Mean Effect (mu*)</div>
            <div class="axis-label y-axis">Variance (sigma)</div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onUnmounted } from 'vue'
import { api } from '@/api/client'
import { useProjectsStore } from '@/stores/projects'

const projectsStore = useProjectsStore()

const selectedMethod = ref<'sobol' | 'morris'>('sobol')
const inputDir = ref('')
const outputDir = ref('')
const targetMetric = ref('T_event_density')
const isRunning = ref(false)
const progressPercent = ref(0)
const currentVariant = ref(0)
const totalVariants = ref(0)
const results = ref<any>(null)

const sobolConfig = ref({
  n_samples: 1024,
  calc_second_order: true,
  seed: 42
})

const morrisConfig = ref({
  n_trajectories: 100,
  num_levels: 4,
  seed: 42
})

const sobolResults = computed(() => {
  if (!results.value?.summary) return null
  const summary = results.value.summary
  return {
    s1: summary.filter((r: any) => r.S1 !== undefined).map((r: any) => ({
      param: r.param || r.parameter || r.name,
      value: r.S1
    })),
    st: summary.filter((r: any) => r.ST !== undefined).map((r: any) => ({
      param: r.param || r.parameter || r.name,
      value: r.ST
    }))
  }
})

const morrisResults = computed(() => {
  if (!results.value?.summary) return null
  const data = results.value.summary.filter((r: any) => r.mu_star !== undefined && r.sigma !== undefined)
  if (data.length === 0) return null

  const maxMuStar = Math.max(...data.map((r: any) => r.mu_star))
  const maxSigma = Math.max(...data.map((r: any) => r.sigma))

  return data.map((r: any) => ({
    param: r.param || r.parameter || r.name,
    mu_star: r.mu_star,
    sigma: r.sigma,
    mu_star_norm: maxMuStar > 0 ? r.mu_star / maxMuStar : 0,
    sigma_norm: maxSigma > 0 ? r.sigma / maxSigma : 0
  }))
})

let pollInterval: number | null = null

async function runAnalysis() {
  if (!projectsStore.currentProject) {
    alert('Please select a project first')
    return
  }

  isRunning.value = true
  progressPercent.value = 0

  const project = projectsStore.currentProject
  const input = inputDir.value || project.audio_dir || project.project_dir
  const output = outputDir.value || `${project.project_dir}/output/global_sensitivity_${selectedMethod.value}`

  const config = {
    analysis: {
      sensitivity: {
        enabled: true,
        method: selectedMethod.value,
        target_metric: targetMetric.value,
        subset: { n_files: 50, seed: 42 },
        indices: { include_all: false, include: [targetMetric.value] },
        [selectedMethod.value]: selectedMethod.value === 'sobol'
          ? sobolConfig.value
          : morrisConfig.value
      }
    }
  }

  try {
    const response = await api.runSensitivityAnalysis(
      config,
      input,
      output,
      selectedMethod.value
    )

    if (response.data?.job_id) {
      startPolling(response.data.job_id)
    }
  } catch (e) {
    console.error('Analysis failed:', e)
    isRunning.value = false
  }
}

function startPolling(jobId: string) {
  pollInterval = window.setInterval(async () => {
    const progressRes = await api.getSensitivityProgress(jobId)
    if (progressRes.data) {
      progressPercent.value = progressRes.data.progress * 100
      currentVariant.value = progressRes.data.current_variant
      totalVariants.value = progressRes.data.total_variants
    }

    const res = await api.getSensitivityResults(jobId)
    if (res.data?.summary && res.data.summary.length > 0) {
      stopPolling()
      isRunning.value = false
      results.value = res.data
    }
  }, 2000)
}

function stopPolling() {
  if (pollInterval) {
    clearInterval(pollInterval)
    pollInterval = null
  }
}

onUnmounted(() => {
  stopPolling()
})
</script>

<style scoped>
.global-sensitivity-view {
  padding: 2rem;
  max-width: 1200px;
  margin: 0 auto;
}

.view-header h1 {
  margin: 0;
  font-size: 1.75rem;
}

.view-subtitle {
  color: var(--text-dim, #94a3b8);
  margin: 0.5rem 0 0;
}

.method-tabs {
  display: flex;
  gap: 0.5rem;
  margin: 1.5rem 0;
}

.method-tab {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem 1.25rem;
  background: var(--glass, rgba(255,255,255,0.05));
  border: 1px solid var(--border, #334155);
  border-radius: 8px;
  color: var(--text-dim, #94a3b8);
  cursor: pointer;
  transition: all 0.2s;
}

.method-tab:hover {
  border-color: var(--yellow, #facc15);
}

.method-tab.active {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--yellow, #facc15);
  color: var(--yellow, #facc15);
}

.method-icon {
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(250, 204, 21, 0.2);
  border-radius: 4px;
  font-weight: bold;
}

.quick-config {
  background: var(--glass, rgba(255,255,255,0.05));
  border: 1px solid var(--border, #334155);
  border-radius: 12px;
  padding: 1.5rem;
}

.quick-config h3,
.quick-config h4 {
  margin: 1rem 0 0.5rem;
  font-size: 0.9rem;
  color: var(--text-dim, #94a3b8);
}

.quick-config h3 {
  margin-top: 0;
}

.config-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 1rem;
  margin-bottom: 1rem;
}

.setting-item label {
  display: block;
  font-size: 0.8rem;
  color: var(--text-dim, #64748b);
  margin-bottom: 0.25rem;
}

.setting-item input,
.setting-item select {
  width: 100%;
  padding: 0.5rem;
  background: rgba(0,0,0,0.2);
  border: 1px solid var(--border, #334155);
  border-radius: 6px;
  color: var(--text, #e2e8f0);
}

.setting-item input[type="checkbox"] {
  width: auto;
}

.run-btn {
  padding: 0.75rem 1.5rem;
  background: var(--yellow, #facc15);
  border: none;
  border-radius: 8px;
  color: #000;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.2s;
}

.run-btn:hover:not(:disabled) {
  opacity: 0.9;
}

.run-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.result-card {
  background: var(--glass, rgba(255,255,255,0.05));
  border: 1px solid var(--border, #334155);
  border-radius: 12px;
  padding: 1.5rem;
  margin-top: 1.5rem;
}

.result-card h3 {
  margin: 0 0 1rem;
}

.indices-section {
  margin: 1.5rem 0;
}

.indices-section h4 {
  margin: 0 0 0.75rem;
  color: var(--text-dim, #94a3b8);
  font-size: 0.9rem;
}

.bar-chart {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.bar-item {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.bar-label {
  width: 150px;
  font-size: 0.85rem;
  font-family: monospace;
  overflow: hidden;
  text-overflow: ellipsis;
}

.bar-track {
  flex: 1;
  height: 24px;
  background: rgba(255,255,255,0.1);
  border-radius: 4px;
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--yellow, #facc15), #fbbf24);
  transition: width 0.3s;
}

.st-fill {
  background: linear-gradient(90deg, #22d3ee, #06b6d4);
}

.bar-value {
  width: 80px;
  text-align: right;
  font-family: monospace;
  font-size: 0.85rem;
  color: var(--yellow, #facc15);
}

.morris-interpretation {
  display: flex;
  gap: 1rem;
  margin-bottom: 1rem;
}

.quadrant {
  flex: 1;
  padding: 0.75rem;
  border-radius: 8px;
  text-align: center;
}

.quadrant.high-nonlinear {
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
}

.quadrant.linear {
  background: rgba(34, 197, 94, 0.1);
  border: 1px solid rgba(34, 197, 94, 0.3);
}

.quadrant.negligible {
  background: rgba(100, 116, 139, 0.1);
  border: 1px solid rgba(100, 116, 139, 0.3);
}

.quadrant-label {
  display: block;
  font-size: 0.8rem;
  font-weight: 600;
}

.quadrant-desc {
  display: block;
  font-size: 0.7rem;
  color: var(--text-dim, #64748b);
  margin-top: 0.25rem;
}

.morris-scatter {
  position: relative;
  height: 300px;
  background: rgba(0,0,0,0.2);
  border: 1px solid var(--border, #334155);
  border-radius: 8px;
  margin-top: 1rem;
}

.scatter-point {
  position: absolute;
  width: 14px;
  height: 14px;
  background: var(--yellow, #facc15);
  border-radius: 50%;
  transform: translate(-50%, 50%);
  cursor: pointer;
  transition: transform 0.2s;
}

.scatter-point:hover {
  transform: translate(-50%, 50%) scale(1.3);
}

.point-label {
  position: absolute;
  left: 20px;
  top: -6px;
  font-size: 0.7rem;
  white-space: nowrap;
  color: var(--text-dim, #94a3b8);
}

.axis-label {
  position: absolute;
  font-size: 0.75rem;
  color: var(--text-dim, #64748b);
}

.x-axis {
  bottom: 8px;
  left: 50%;
  transform: translateX(-50%);
}

.y-axis {
  left: 8px;
  top: 50%;
  transform: rotate(-90deg) translateX(-50%);
  transform-origin: left center;
}

.progress-container {
  margin: 1.5rem 0;
}

.progress-bar {
  height: 8px;
  background: rgba(255,255,255,0.1);
  border-radius: 4px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--yellow, #facc15), #22c55e);
  transition: width 0.3s;
}

.progress-info {
  display: flex;
  justify-content: space-between;
  margin-top: 0.5rem;
  font-size: 0.8rem;
  color: var(--text-dim, #94a3b8);
}

.results-section {
  margin-top: 1.5rem;
}
</style>
