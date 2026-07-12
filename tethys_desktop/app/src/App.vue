<script setup lang="ts">
import { onMounted, onUnmounted, watch, ref } from 'vue'
import AppLayout from "@/layouts/AppLayout.vue"
import SplashScreen from "@/components/SplashScreen.vue"
import { websocket } from '@/api/websocket'
import { useConfigStore } from '@/stores/config'
import { useProjectsStore } from '@/stores/projects'
import { useSitesStore } from '@/stores/sites'
import { useJobsStore } from '@/stores/jobs'

const configStore = useConfigStore()
const projectsStore = useProjectsStore()
const sitesStore = useSitesStore()
const jobsStore = useJobsStore()

// Splash screen state
const showSplash = ref(true)
const hideSplash = () => {
  showSplash.value = false
}

// React to project changes
watch(() => projectsStore.currentProject, async (newProject, oldProject) => {
  if (newProject) {
    // Persist selection
    localStorage.setItem('lastProjectId', newProject.id)
    // Load sites for new project
    await sitesStore.loadSites()
    // Load existing results if any
    await jobsStore.loadProjectResults(newProject.id)
  } else if (oldProject && !newProject) {
    // Project was deselected - clear sites
    sitesStore.sites = []
    sitesStore.selectedSiteId = null
    localStorage.removeItem('lastProjectId')
  }
})

onMounted(async () => {
  // Connect WebSocket for real-time updates
  websocket.connect()
  
  // Load initial data (don't load sites yet - wait for project selection)
  await Promise.all([
    configStore.fetchPresets(),
    projectsStore.loadProjects()
  ])
  
  // Restore last project selection
  const lastProjectId = localStorage.getItem('lastProjectId')
  if (lastProjectId && projectsStore.projects.some(p => p.id === lastProjectId)) {
    await projectsStore.selectProject(lastProjectId)
    // Load sites only after project is selected
    await sitesStore.loadSites()
  } else {
    // No project selected - ensure sites are cleared
    sitesStore.sites = []
    sitesStore.selectedSiteId = null
  }
})

onUnmounted(() => {
  websocket.disconnect()
})
</script>

<template>
  <SplashScreen v-if="showSplash" @complete="hideSplash" />
  <AppLayout v-else />
</template>

<style>
/* Background layers */
.bg-layer {
  position: fixed;
  inset: 0;
  z-index: 0;
}

.bg-image {
  background: url("https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=1920")
    center/cover;
  filter: blur(12px) brightness(0.3) saturate(0.8);
}

.bg-gradient {
  background: radial-gradient(
      ellipse 60% 40% at 50% 100%,
      rgba(0, 0, 0, 0.95) 0%,
      transparent 70%
    ),
    radial-gradient(
      ellipse 60% 40% at 50% 0%,
      rgba(0, 0, 0, 0.9) 0%,
      transparent 60%
    ),
    linear-gradient(
      180deg,
      rgba(0, 0, 0, 0.4) 0%,
      rgba(0, 0, 0, 0.3) 50%,
      rgba(0, 0, 0, 0.5) 100%
    );
  z-index: 1;
}

.bg-noise {
  opacity: 0.02;
  background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
  z-index: 2;
}
</style>
