<template>
  <div class="source-manager">
    <div class="manager-header">
      <h3>{{ t('analysis.audioSources') }}</h3>
      <button class="btn-add" @click="handleAddSource">
        <span class="icon">+</span> {{ t('actions.addSource') }}
      </button>
    </div>

    <div v-if="sources.length === 0" class="empty-state">
      <p>{{ t('messages.noAudioSources') }}</p>
    </div>

    <div v-else class="source-list">
      <div v-for="source in sources" :key="source" class="source-item">
        <div class="source-info">
          <span class="source-icon">📁</span>
          <span class="source-path" :title="source">{{ getBasename(source) }}</span>
          <span class="source-full-path">{{ source }}</span>
        </div>
        <button class="btn-remove" @click="handleRemoveSource(source)" :title="t('actions.delete')">
          🗑️
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useProjectsStore } from '@/stores/projects'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'

const { t } = useI18n()
const projectsStore = useProjectsStore()

const sources = computed(() => projectsStore.currentProject?.audio_sources || [])

function getBasename(path: string) {
  return path.split(/[/\\]/).pop() || path
}

async function handleAddSource() {
  try {
    const response = await api.browseFolder(undefined, t('actions.addSource'))
    if (response.data?.selected && response.data.path) {
      await projectsStore.addAudioSource(response.data.path)
    }
  } catch (e) {
    console.error('Failed to add source:', e)
  }
}

async function handleRemoveSource(path: string) {
  if (confirm(t('messages.confirmDeleteSource'))) {
    await projectsStore.removeAudioSource(path)
  }
}
</script>

<style scoped>
.source-manager {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 1rem;
  background: var(--glass-background, rgba(0, 0, 0, 0.2));
  border-radius: 8px;
  border: 1px solid var(--glass-border, rgba(255, 255, 255, 0.1));
}

.manager-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.manager-header h3 {
  margin: 0;
  font-size: 1.1rem;
  color: var(--accent-primary, #facc15);
}

.btn-add {
  padding: 0.5rem 1rem;
  background: var(--accent-primary, #facc15);
  color: #000;
  border: none;
  border-radius: 4px;
  font-weight: 600;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  transition: all 0.2s;
}

.btn-add:hover {
  filter: brightness(1.1);
  transform: translateY(-1px);
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: var(--text-muted, #94a3b8);
  font-style: italic;
  border: 1px dashed var(--glass-border, rgba(255, 255, 255, 0.1));
  border-radius: 4px;
}

.source-list {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.source-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.75rem;
  background: rgba(255, 255, 255, 0.05);
  border-radius: 6px;
  transition: background 0.2s;
}

.source-item:hover {
  background: rgba(255, 255, 255, 0.1);
}

.source-info {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  overflow: hidden;
}

.source-path {
  font-weight: 600;
  color: var(--text-primary, #f8fafc);
  white-space: nowrap;
}

.source-full-path {
  font-size: 0.8rem;
  color: var(--text-muted, #94a3b8);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.btn-remove {
  background: none;
  border: none;
  cursor: pointer;
  font-size: 1.1rem;
  padding: 0.25rem;
  border-radius: 4px;
  transition: background 0.2s;
}

.btn-remove:hover {
  background: rgba(239, 68, 68, 0.2);
}
</style>
