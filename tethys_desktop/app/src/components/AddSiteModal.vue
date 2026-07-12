<script setup lang="ts">
/**
 * AddSiteModal Component
 *
 * Modal for adding new analysis sites with location and audio directory.
 */
import { ref, computed, watch } from "vue";
import { useSitesStore } from "@/stores/sites";
import { useI18n } from "vue-i18n";
import DirectoryPicker from "./DirectoryPicker.vue";

interface Props {
  visible: boolean;
  initialLat?: number;
  initialLon?: number;
}

const props = withDefaults(defineProps<Props>(), {
  visible: false,
  initialLat: 0,
  initialLon: 0,
});

const emit = defineEmits<{
  close: [];
  "site-created": [siteId: string];
}>();

const { t } = useI18n();
const sitesStore = useSitesStore();

// Form state
const siteName = ref("");
const siteDescription = ref("");
const audioDir = ref("");
const latitude = ref<number>(props.initialLat);
const longitude = ref<number>(props.initialLon);
const audioDirValid = ref(false);
const isCreating = ref(false);

// Watch for prop changes to update local refs
watch(
  () => props.initialLat,
  (val) => {
    latitude.value = val;
  }
);
watch(
  () => props.initialLon,
  (val) => {
    longitude.value = val;
  }
);

// Computed
const canCreate = computed(() => {
  // Only require site name - audio directory is optional
  const hasName = siteName.value.trim().length > 0;
  // If audio dir is provided, it must be valid
  const audioOk = !audioDir.value.trim() || audioDirValid.value;
  return hasName && audioOk;
});

// Actions
async function handleCreate() {
  if (!canCreate.value) return;

  // Get current project_id from projects store
  const { useProjectsStore } = await import("@/stores/projects");
  const projectsStore = useProjectsStore();
  
  if (!projectsStore.currentProjectId) {
    console.error("No project selected - cannot create site");
    return;
  }

  isCreating.value = true;

  try {
    const site = await sitesStore.addSite({
      name: siteName.value.trim(),
      latitude: latitude.value,
      longitude: longitude.value,
      file_count: 0,
      description: siteDescription.value.trim(),
      audio_dir: audioDir.value.trim() || undefined,
    }, projectsStore.currentProjectId);

    if (site) {
      emit("site-created", site.id);
      emit("close");
      resetForm();
    }
  } finally {
    isCreating.value = false;
  }
}

function resetForm() {
  siteName.value = "";
  siteDescription.value = "";
  audioDir.value = "";
  latitude.value = props.initialLat;
  longitude.value = props.initialLon;
  audioDirValid.value = false;
}

function handleAudioValidated(result: { valid: boolean }) {
  audioDirValid.value = result.valid;
}
</script>

<template>
  <Teleport to="body">
    <div v-if="visible" class="modal-overlay" @click.self="$emit('close')">
      <div class="modal-container">
        <!-- Header -->
        <div class="modal-header">
          <h2>{{ t("site.addNewSite") }}</h2>
          <button class="close-btn" @click="$emit('close')">&times;</button>
        </div>

        <!-- Content -->
        <div class="modal-content">
          <div class="form-group">
            <label>{{ t("site.siteName") }} *</label>
            <input v-model="siteName" type="text" class="text-input" />
          </div>

          <div class="form-group">
            <label>{{ t("project.locationHint") }}</label>
            <textarea
              v-model="siteDescription"
              class="text-input textarea"
              rows="2"
            ></textarea>
          </div>

          <DirectoryPicker
            v-model="audioDir"
            :label="
              t('project.audioDirectory') + ' (' + t('common.optional') + ')'
            "
            type="audio"
            @validated="handleAudioValidated"
          />

          <div class="location-row">
            <div class="form-group">
              <label>{{ t("site.latitude") }}</label>
              <input
                v-model.number="latitude"
                type="number"
                step="0.0001"
                class="text-input"
              />
            </div>
            <div class="form-group">
              <label>{{ t("site.longitude") }}</label>
              <input
                v-model.number="longitude"
                type="number"
                step="0.0001"
                class="text-input"
              />
            </div>
          </div>
        </div>

        <!-- Footer -->
        <div class="modal-footer">
          <button class="btn-secondary" @click="$emit('close')">
            {{ t("actions.cancel") }}
          </button>
          <button
            class="btn-primary"
            :disabled="!canCreate || isCreating"
            @click="handleCreate"
          >
            {{ isCreating ? t("project.creating") : t("actions.addSite") }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.7);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.modal-container {
  width: 90%;
  max-width: 500px;
  max-height: 80vh;
  background: var(--bg-secondary, #1e293b);
  border: 1px solid var(--border-color, #334155);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 1.5rem;
  border-bottom: 1px solid var(--border-color, #334155);
}

.modal-header h2 {
  margin: 0;
  font-size: 1.1rem;
  color: var(--text-primary, #f1f5f9);
}

.close-btn {
  background: none;
  border: none;
  font-size: 1.5rem;
  color: var(--text-secondary, #94a3b8);
  cursor: pointer;
  line-height: 1;
}

.close-btn:hover {
  color: var(--text-primary, #f1f5f9);
}

.modal-content {
  flex: 1;
  overflow-y: auto;
  padding: 1.5rem;
}

.form-group {
  margin-bottom: 1rem;
}

.form-group label {
  display: block;
  margin-bottom: 0.375rem;
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.text-input {
  width: 100%;
  padding: 0.75rem 1rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.95rem;
}

.text-input:focus {
  outline: none;
  border-color: var(--accent-primary, #facc15);
}

.textarea {
  resize: vertical;
  min-height: 60px;
}

.location-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1rem;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
  padding: 1rem 1.5rem;
  border-top: 1px solid var(--border-color, #334155);
}

.btn-secondary {
  padding: 0.625rem 1.25rem;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  border-radius: 6px;
  cursor: pointer;
}

.btn-secondary:hover {
  border-color: var(--text-secondary, #94a3b8);
  color: var(--text-primary, #f1f5f9);
}

.btn-primary {
  padding: 0.625rem 1.25rem;
  background: var(--accent-primary, #facc15);
  color: var(--bg-primary, #0f172a);
  border: none;
  border-radius: 6px;
  font-weight: 600;
  cursor: pointer;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
