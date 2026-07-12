import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'map',
    component: () => import('@/views/MapView.vue'),
    meta: { title: 'World Map' }
  },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/DashboardView.vue'),
    meta: { title: 'Dashboard' }
  },
  {
    path: '/waveform',
    name: 'waveform',
    component: () => import('@/views/WaveformView.vue'),
    meta: { title: 'Waveform' }
  },
  {
    path: '/spectrogram',
    name: 'spectrogram',
    component: () => import('@/views/SpectrogramView.vue'),
    meta: { title: 'Spectrogram' }
  },
  {
    path: '/acoustic',
    name: 'acoustic',
    component: () => import('@/views/AcousticView.vue'),
    meta: { title: 'Acoustic Indices' }
  },
  {
    path: '/species',
    name: 'species',
    component: () => import('@/views/SpeciesView.vue'),
    meta: { title: 'Species Recognition' }
  },
  {
    path: '/events',
    name: 'events',
    component: () => import('@/views/EventsView.vue'),
    meta: { title: 'Sound Events' }
  },
  {
    path: '/ht-metrics',
    name: 'ht-metrics',
    component: () => import('@/views/HTMetricsView.vue'),
    meta: { title: 'H-T Metrics' }
  },
  {
    path: '/batch',
    name: 'analysis-center',
    component: () => import('@/views/BatchView.vue'),
    meta: { title: 'Analysis Center' }
  },
  {
    path: '/results',
    name: 'results',
    component: () => import('@/views/ResultsView.vue'),
    meta: { title: 'Results' }
  },
  {
    path: '/sensitivity-results',
    name: 'sensitivity-results',
    component: () => import('@/views/SensitivityView.vue'),
    meta: { title: 'Sensitivity Analysis' }
  },
  {
    path: '/analysis/global-sensitivity',
    name: 'global-sensitivity',
    component: () => import('@/views/GlobalSensitivityView.vue'),
    meta: { title: 'Global Sensitivity' }
  },
  {
    path: '/comparison',
    name: 'comparison',
    component: () => import('@/views/ComparisonView.vue'),
    meta: { title: 'Comparison' }
  },
  {
    path: '/io-manager',
    name: 'io-manager',
    component: () => import('@/views/IOManagerView.vue'),
    meta: { title: 'I/O Manager' }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
