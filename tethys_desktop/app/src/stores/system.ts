import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

export const useSystemStore = defineStore('system', () => {
  // State
  const isOnline = ref(true)
  const dbStatus = ref<'OK' | 'ERROR' | 'CONNECTING'>('OK')
  const cpuPercent = ref(0)
  const gpuPercent = ref(0)
  const memoryPercent = ref(0)
  const vramUsed = ref(0)
  const vramTotal = ref(10)
  const dataPoints = ref(159600)
  const accuracy = ref(98.7)

  // Computed
  const vramPercent = computed(() => {
    if (vramTotal.value === 0) return 0
    return Math.round((vramUsed.value / vramTotal.value) * 100)
  })

  const formattedDataPoints = computed(() => {
    if (dataPoints.value >= 1000) {
      return `${(dataPoints.value / 1000).toFixed(1)}K`
    }
    return dataPoints.value.toString()
  })

  // Actions
  function updateGpuStats(stats: {
    utilization: number
    memory_used_gb: number
    memory_total_gb: number
  }) {
    gpuPercent.value = stats.utilization
    vramUsed.value = stats.memory_used_gb
    vramTotal.value = stats.memory_total_gb
  }

  function updateCpuStats(stats: {
    cpu_percent: number
    memory_percent: number
  }) {
    cpuPercent.value = stats.cpu_percent
    memoryPercent.value = stats.memory_percent
  }

  function setOnlineStatus(online: boolean) {
    isOnline.value = online
  }

  function setDbStatus(status: 'OK' | 'ERROR' | 'CONNECTING') {
    dbStatus.value = status
  }

  return {
    // State
    isOnline,
    dbStatus,
    cpuPercent,
    gpuPercent,
    memoryPercent,
    vramUsed,
    vramTotal,
    dataPoints,
    accuracy,
    // Computed
    vramPercent,
    formattedDataPoints,
    // Actions
    updateGpuStats,
    updateCpuStats,
    setOnlineStatus,
    setDbStatus
  }
})
