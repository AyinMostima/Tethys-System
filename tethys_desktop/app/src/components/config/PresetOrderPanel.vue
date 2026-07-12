<script setup lang="ts">
import { ref, computed, onMounted, nextTick } from 'vue';
import { useConfigStore } from '@/stores/config';
import type { PresetOrderItem, PresetOrderScheme } from '@/stores/config';

const configStore = useConfigStore();

// Emit close event (defined for parent component access)
defineEmits<{
  (e: 'close'): void;
}>();

// State
const editingScheme = ref<PresetOrderScheme | null>(null);
const editingItems = ref<PresetOrderItem[]>([]);
const availablePresets = ref<string[]>([]);
const showAvailablePresets = ref(false);
const draggedItem = ref<PresetOrderItem | null>(null);
const isDragging = ref(false);
const dragOverItem = ref<PresetOrderItem | null>(null);
// Enhanced: Track drop position (above or below target)
const dragOverPosition = ref<'above' | 'below' | null>(null);
// Enhanced: Track focused item for keyboard navigation
const focusedItemId = ref<string | null>(null);

// Scheme management
const showNewSchemeModal = ref(false);
const newSchemeName = ref('');
const newSchemeDescription = ref('');

// Computed
const sortedItems = computed(() => {
  return [...editingItems.value].sort((a, b) => a.priority - b.priority);
});

const enabledCount = computed(() => {
  return editingItems.value.filter(item => item.enabled).length;
});

// Get count of enabled analyzers in current config
function getEnabledAnalyzersCount(): number {
  const analyzers = configStore.config?.analyzer;
  if (!analyzers) return 0;
  return Object.values(analyzers).filter((a: any) => a && a.enabled).length;
}

// Load available presets
onMounted(async () => {
  await configStore.fetchPresets();
  availablePresets.value = configStore.presets.map(p => p.name);
  configStore.loadPresetOrderSchemes();
});

// Functions
function createNewScheme() {
  if (!newSchemeName.value.trim()) {
    alert('Please enter a scheme name');
    return;
  }

  const newScheme = configStore.createPresetOrderScheme(
    newSchemeName.value,
    newSchemeDescription.value
  );

  editingScheme.value = newScheme;
  editingItems.value = [...newScheme.items];
  newSchemeName.value = '';
  newSchemeDescription.value = '';
  showNewSchemeModal.value = false;
}

function loadScheme(schemeId: string) {
  const scheme = configStore.presetOrderSchemes.find(s => s.id === schemeId);
  if (scheme) {
    editingScheme.value = scheme;
    editingItems.value = [...scheme.items];
  }
}

function saveScheme() {
  if (!editingScheme.value) return;

  configStore.updatePresetOrderScheme(editingScheme.value.id, {
    items: editingItems.value
  });

  alert('Scheme saved successfully');
}

function applyScheme() {
  if (!editingScheme.value) return;

  configStore.loadPresetsByPriority(editingScheme.value.id);
}

function addPreset(presetName: string) {
  const newPriority = editingItems.value.length > 0
    ? Math.max(...editingItems.value.map(i => i.priority)) + 1
    : 0;

  const newItem: PresetOrderItem = {
    id: `item_${Date.now()}`,
    name: presetName,
    priority: newPriority,
    enabled: true
  };

  editingItems.value.push(newItem);
  showAvailablePresets.value = false;
}

function removePreset(itemId: string) {
  const index = editingItems.value.findIndex(i => i.id === itemId);
  if (index !== -1) {
    editingItems.value.splice(index, 1);
    reorderPriorities();
  }
}

function togglePresetEnabled(itemId: string) {
  const item = editingItems.value.find(i => i.id === itemId);
  if (item) {
    item.enabled = !item.enabled;
  }
}

function reorderPriorities() {
  editingItems.value = editingItems.value
    .sort((a, b) => a.priority - b.priority)
    .map((item, index) => ({ ...item, priority: index }));
}

// Enhanced: Move preset by keyboard (Ctrl+Arrow)
function movePresetByKeyboard(itemId: string, direction: 'up' | 'down') {
  const sorted = sortedItems.value;
  const currentIndex = sorted.findIndex(item => item.id === itemId);
  if (currentIndex === -1) return;

  const targetIndex = direction === 'up' ? currentIndex - 1 : currentIndex + 1;
  if (targetIndex < 0 || targetIndex >= sorted.length) return;
  
  // Get actual items from editingItems to modify
  const currentItem = editingItems.value.find(i => i.id === itemId);
  const targetItem = editingItems.value.find(i => i.id === sorted[targetIndex].id);
  
  if (currentItem && targetItem) {
    // Swap priorities
    const tempPriority = currentItem.priority;
    currentItem.priority = targetItem.priority;
    targetItem.priority = tempPriority;
    
    // Keep focus on moved item
    focusedItemId.value = itemId;
    
    // Focus the element after DOM update
    nextTick(() => {
      const el = document.querySelector(`[data-item-id="${itemId}"]`) as HTMLElement;
      if (el) el.focus();
    });
  }
}

// Enhanced: Keyboard event handler
function onKeyDown(event: KeyboardEvent, item: PresetOrderItem) {
  if (event.ctrlKey || event.metaKey) {
    if (event.key === 'ArrowUp') {
      event.preventDefault();
      movePresetByKeyboard(item.id, 'up');
    } else if (event.key === 'ArrowDown') {
      event.preventDefault();
      movePresetByKeyboard(item.id, 'down');
    }
  } else if (event.key === 'Delete' || event.key === 'Backspace') {
    event.preventDefault();
    removePreset(item.id);
  } else if (event.key === ' ' || event.key === 'Enter') {
    event.preventDefault();
    togglePresetEnabled(item.id);
  }
}

// Enhanced: Set focus state
function onItemFocus(itemId: string) {
  focusedItemId.value = itemId;
}

function onItemBlur() {
  focusedItemId.value = null;
}

// Drag and Drop handlers with enhanced position tracking
function onDragStart(event: DragEvent, item: PresetOrderItem) {
  isDragging.value = true;
  draggedItem.value = item;
  dragOverItem.value = null;
  dragOverPosition.value = null;
  
  // Set drag image and effects
  event.dataTransfer!.effectAllowed = 'move';
  event.dataTransfer!.setData('presetId', item.id);
  
  // Add custom drag class for styling
  setTimeout(() => {
    const target = event.target as HTMLElement;
    if (target) {
      target.classList.add('dragging');
    }
  }, 0);
}

// Enhanced: Track drop position based on mouse Y coordinate
function onDragOver(event: DragEvent, targetItem: PresetOrderItem) {
  event.preventDefault();
  event.dataTransfer!.dropEffect = 'move';
  
  if (!draggedItem.value || draggedItem.value.id === targetItem.id) {
    dragOverItem.value = null;
    dragOverPosition.value = null;
    return;
  }
  
  dragOverItem.value = targetItem;
  
  // Determine if dropping above or below based on mouse position
  const target = event.currentTarget as HTMLElement;
  const rect = target.getBoundingClientRect();
  const midY = rect.top + rect.height / 2;
  dragOverPosition.value = event.clientY < midY ? 'above' : 'below';
}

function onDragLeave(event: DragEvent) {
  // Only clear if leaving the list entirely
  const relatedTarget = event.relatedTarget as HTMLElement;
  if (!relatedTarget || !relatedTarget.closest('.preset-list')) {
    dragOverItem.value = null;
    dragOverPosition.value = null;
  }
}

// Enhanced: Drop with position awareness
function onDrop(event: DragEvent, targetItem: PresetOrderItem) {
  event.preventDefault();
  
  if (!draggedItem.value || draggedItem.value.id === targetItem.id) {
    clearDragState();
    return;
  }

  const draggedId = event.dataTransfer!.getData('presetId');
  const draggedIndex = editingItems.value.findIndex(item => item.id === draggedId);
  let targetIndex = editingItems.value.findIndex(item => item.id === targetItem.id);

  if (draggedIndex === -1 || targetIndex === -1) {
    clearDragState();
    return;
  }

  // Remove from old position
  const [movedItem] = editingItems.value.splice(draggedIndex, 1);
  
  // Adjust target index if needed (after removal)
  if (draggedIndex < targetIndex) {
    targetIndex--;
  }
  
  // Insert at new position based on drop position
  const insertIndex = dragOverPosition.value === 'below' ? targetIndex + 1 : targetIndex;
  editingItems.value.splice(insertIndex, 0, movedItem);

  reorderPriorities();
  clearDragState();
}

function clearDragState() {
  draggedItem.value = null;
  dragOverItem.value = null;
  dragOverPosition.value = null;
  isDragging.value = false;
}

function onDragEnd(event: DragEvent) {
  // Remove dragging class
  const target = event.target as HTMLElement;
  if (target) {
    target.classList.remove('dragging');
  }
  clearDragState();
}
</script>

<template>
  <div class="preset-order-panel">
    <!-- Header -->
    <div class="panel-header">
      <h3>Preset Priority Manager</h3>
      <p class="subtitle">
        Order presets by priority (0 = highest). Higher priority overrides lower priority settings.
      </p>
    </div>

    <!-- Current Configuration Summary -->
    <div class="current-config-summary">
      <h4>Current Configuration</h4>
      <div class="config-grid">
        <div class="config-item">
          <span class="config-label">Active Analyzers</span>
          <span class="config-value">{{ getEnabledAnalyzersCount() }}</span>
        </div>
        <div class="config-item">
          <span class="config-label">Batch Size</span>
          <span class="config-value">{{ configStore.config?.global?.batch_size || '-' }}</span>
        </div>
        <div class="config-item">
          <span class="config-label">Denoising</span>
          <span class="config-value">{{ configStore.config?.global?.denoising?.enabled ? 'ON' : 'OFF' }}</span>
        </div>
        <div class="config-item">
          <span class="config-label">Current Preset</span>
          <span class="config-value highlight">{{ configStore.currentPreset || 'Custom' }}</span>
        </div>
      </div>
    </div>

    <!-- Scheme Selection -->
    <div class="scheme-selector" v-if="!editingScheme">
      <h4>Select or Create Scheme</h4>
      <div class="scheme-list">
        <div
          v-for="scheme in configStore.presetOrderSchemes"
          :key="scheme.id"
          class="scheme-card"
          @click="loadScheme(scheme.id)"
        >
          <div class="scheme-name">{{ scheme.name }}</div>
          <div class="scheme-description">{{ scheme.description || 'No description' }}</div>
          <div class="scheme-info">
            {{ scheme.items.filter(i => i.enabled).length }} / {{ scheme.items.length }} presets
          </div>
          <button
            class="btn-delete-scheme"
            @click.stop="configStore.deletePresetOrderScheme(scheme.id)"
          >
            Delete
          </button>
        </div>

        <div class="scheme-card new-scheme-card" @click="showNewSchemeModal = true">
          <div class="new-scheme-icon">+</div>
          <div>Create New Scheme</div>
        </div>
      </div>
    </div>

    <!-- Editor -->
    <div class="scheme-editor" v-if="editingScheme">
      <div class="editor-header">
        <div class="scheme-title">
          <h4>{{ editingScheme.name }}</h4>
          <span class="preset-count">{{ enabledCount }} / {{ editingItems.length }} enabled</span>
        </div>
        <div class="editor-actions">
          <button class="btn-secondary" @click="editingScheme = null">Back</button>
          <button class="btn-secondary" @click="saveScheme">Save</button>
          <button class="btn-primary" @click="applyScheme">Apply & Load</button>
        </div>
      </div>

      <!-- Available Presets -->
      <div class="available-presets-section">
        <button class="btn-add-presets" @click="showAvailablePresets = !showAvailablePresets">
          {{ showAvailablePresets ? 'Hide' : 'Show' }} Available Presets
        </button>

        <div class="available-presets-grid" v-if="showAvailablePresets">
          <div
            v-for="preset in availablePresets"
            :key="preset"
            class="available-preset-item"
            @click="addPreset(preset)"
          >
            {{ preset }}
          </div>
        </div>
      </div>

      <!-- Ordered Preset List -->
      <div class="preset-list">
        <!-- Keyboard hints -->
        <div class="keyboard-hints">
          <span>Tips: Ctrl+Arrow to reorder, Space/Enter to toggle, Delete to remove</span>
        </div>
        
        <div
          v-for="item in sortedItems"
          :key="item.id"
          class="preset-item"
          :class="{
            'disabled': !item.enabled,
            'dragging': isDragging && draggedItem?.id === item.id,
            'drag-over-above': dragOverItem?.id === item.id && dragOverPosition === 'above',
            'drag-over-below': dragOverItem?.id === item.id && dragOverPosition === 'below',
            'focused': focusedItemId === item.id
          }"
          :data-item-id="item.id"
          draggable="true"
          tabindex="0"
          @dragstart="onDragStart($event, item)"
          @dragover="(e: DragEvent) => onDragOver(e, item)"
          @dragleave="onDragLeave"
          @drop="onDrop($event, item)"
          @dragend="onDragEnd"
          @keydown="onKeyDown($event, item)"
          @focus="onItemFocus(item.id)"
          @blur="onItemBlur"
        >
          <div class="preset-handle">
            <span class="drag-icon">::</span>
            <span class="priority-badge">#{{ item.priority }}</span>
          </div>

          <div class="preset-info">
            <div class="preset-name">{{ item.name }}</div>
          </div>

          <div class="preset-actions">
            <button
              class="btn-toggle"
              :class="{ 'active': item.enabled }"
              @click="togglePresetEnabled(item.id)"
            >
              {{ item.enabled ? 'ON' : 'OFF' }}
            </button>
            <button class="btn-remove" @click="removePreset(item.id)">Remove</button>
          </div>
        </div>

        <div class="empty-state" v-if="editingItems.length === 0">
          <p>No presets added yet. Click "Show Available Presets" to add presets.</p>
        </div>
      </div>
    </div>

    <!-- New Scheme Modal -->
    <div class="modal-overlay" v-if="showNewSchemeModal" @click.self="showNewSchemeModal = false">
      <div class="modal-content">
        <h3>Create New Preset Order Scheme</h3>

        <div class="form-group">
          <label>Scheme Name</label>
          <input
            v-model="newSchemeName"
            type="text"
            placeholder="e.g., Bird Research High Priority"
            @keyup.enter="createNewScheme"
          />
        </div>

        <div class="form-group">
          <label>Description (optional)</label>
          <textarea
            v-model="newSchemeDescription"
            placeholder="Describe the purpose of this scheme..."
            rows="3"
          ></textarea>
        </div>

        <div class="modal-actions">
          <button class="btn-secondary" @click="showNewSchemeModal = false">Cancel</button>
          <button class="btn-primary" @click="createNewScheme">Create</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.preset-order-panel {
  padding: 20px;
  background: #1a1a2e;
  border-radius: 8px;
  color: #e0e0e0;
}

.panel-header {
  margin-bottom: 24px;
}

.panel-header h3 {
  margin: 0 0 8px 0;
  font-size: 20px;
  font-weight: 600;
  color: #00d4ff;
}

.subtitle {
  margin: 0;
  font-size: 13px;
  color: #a0a0a0;
  line-height: 1.5;
}

/* Scheme Selector */
.scheme-selector h4 {
  margin: 0 0 16px 0;
  font-size: 16px;
  color: #e0e0e0;
}

.scheme-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 12px;
}

.scheme-card {
  background: #252542;
  border: 1px solid #3a3a5a;
  border-radius: 8px;
  padding: 16px;
  cursor: pointer;
  transition: all 0.2s;
  position: relative;
}

.scheme-card:hover {
  border-color: #00d4ff;
  background: #2a2a4a;
}

.scheme-name {
  font-size: 14px;
  font-weight: 600;
  color: #e0e0e0;
  margin-bottom: 4px;
}

.scheme-description {
  font-size: 12px;
  color: #a0a0a0;
  margin-bottom: 8px;
}

.scheme-info {
  font-size: 11px;
  color: #00d4ff;
}

.btn-delete-scheme {
  position: absolute;
  top: 8px;
  right: 8px;
  background: #3a3a5a;
  border: none;
  color: #ff6b6b;
  padding: 4px 8px;
  font-size: 11px;
  border-radius: 4px;
  cursor: pointer;
}

.btn-delete-scheme:hover {
  background: #ff6b6b;
  color: white;
}

.new-scheme-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 100px;
  border-style: dashed;
}

.new-scheme-icon {
  font-size: 32px;
  color: #00d4ff;
  margin-bottom: 8px;
}

/* Editor */
.scheme-editor {
  margin-top: 20px;
}

.editor-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid #3a3a5a;
}

.scheme-title h4 {
  margin: 0 0 4px 0;
  font-size: 16px;
  color: #e0e0e0;
}

.preset-count {
  font-size: 12px;
  color: #00d4ff;
}

.editor-actions {
  display: flex;
  gap: 8px;
}

/* Available Presets */
.available-presets-section {
  margin-bottom: 16px;
}

.btn-add-presets {
  background: #3a3a5a;
  border: none;
  color: #e0e0e0;
  padding: 8px 16px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
}

.btn-add-presets:hover {
  background: #4a4a6a;
}

.available-presets-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 8px;
  margin-top: 12px;
}

.available-preset-item {
  background: #252542;
  border: 1px solid #3a3a5a;
  padding: 8px 12px;
  border-radius: 4px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.available-preset-item:hover {
  border-color: #00d4ff;
  background: #2a2a4a;
}

/* Preset List */
.preset-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.preset-item {
  display: flex;
  align-items: center;
  gap: 12px;
  background: #252542;
  border: 1px solid #3a3a5a;
  border-radius: 6px;
  padding: 12px;
  transition: all 0.2s;
  cursor: move;
}

.preset-item:hover {
  border-color: #4a4a6a;
  background: #2a2a4a;
}

.preset-item.disabled {
  opacity: 0.5;
}

.preset-item.dragging {
  opacity: 0.5;
  border-color: #00d4ff;
}

.preset-handle {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  min-width: 40px;
}

.drag-icon {
  color: #6a6a8a;
  font-size: 16px;
  letter-spacing: 2px;
}

.priority-badge {
  background: #00d4ff;
  color: #1a1a2e;
  font-size: 10px;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 3px;
}

.preset-info {
  flex: 1;
}

.preset-name {
  font-size: 14px;
  font-weight: 500;
  color: #e0e0e0;
}

.preset-actions {
  display: flex;
  gap: 8px;
}

.btn-toggle {
  background: #3a3a5a;
  border: none;
  color: #a0a0a0;
  padding: 6px 12px;
  font-size: 11px;
  border-radius: 4px;
  cursor: pointer;
  font-weight: 600;
}

.btn-toggle.active {
  background: #00d4ff;
  color: #1a1a2e;
}

.btn-remove {
  background: #3a3a5a;
  border: none;
  color: #ff6b6b;
  padding: 6px 12px;
  font-size: 11px;
  border-radius: 4px;
  cursor: pointer;
}

.btn-remove:hover {
  background: #ff6b6b;
  color: white;
}

.empty-state {
  text-align: center;
  padding: 40px;
  color: #6a6a8a;
  font-size: 14px;
}

/* Modal */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.modal-content {
  background: #1a1a2e;
  border: 1px solid #3a3a5a;
  border-radius: 8px;
  padding: 24px;
  min-width: 400px;
  max-width: 500px;
}

.modal-content h3 {
  margin: 0 0 20px 0;
  font-size: 18px;
  color: #00d4ff;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  margin-bottom: 6px;
  font-size: 13px;
  color: #a0a0a0;
}

.form-group input,
.form-group textarea {
  width: 100%;
  background: #252542;
  border: 1px solid #3a3a5a;
  border-radius: 4px;
  padding: 10px;
  color: #e0e0e0;
  font-size: 14px;
  box-sizing: border-box;
}

.form-group input:focus,
.form-group textarea:focus {
  outline: none;
  border-color: #00d4ff;
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 20px;
}

/* Buttons */
.btn-primary {
  background: #00d4ff;
  border: none;
  color: #1a1a2e;
  padding: 8px 16px;
  border-radius: 4px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.btn-primary:hover {
  background: #00b8e6;
}

.btn-secondary {
  background: #3a3a5a;
  border: none;
  color: #e0e0e0;
  padding: 8px 16px;
  border-radius: 4px;
  font-size: 13px;
  cursor: pointer;
}

.btn-secondary:hover {
  background: #4a4a6a;
}

/* Current Configuration Summary */
.current-config-summary {
  background: #252542;
  border: 1px solid #3a3a5a;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 24px;
}

.current-config-summary h4 {
  margin: 0 0 12px 0;
  font-size: 14px;
  color: #a0a0a0;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.config-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
}

.config-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  background: #1a1a2e;
  border-radius: 4px;
}

.config-label {
  font-size: 12px;
  color: #a0a0a0;
}

.config-value {
  font-size: 13px;
  font-weight: 600;
  color: #e0e0e0;
}

.config-value.highlight {
  color: #00d4ff;
}

/* Enhanced Drag & Drop Visual Feedback */
.preset-item {
  position: relative;
  transition: transform 0.15s ease, box-shadow 0.15s ease, background 0.15s ease;
}

.preset-item.dragging {
  opacity: 0.4;
  transform: scale(0.98);
  box-shadow: 0 0 0 2px rgba(0, 212, 255, 0.3);
}

/* Drop position indicators */
.preset-item.drag-over-above {
  background: linear-gradient(to bottom, rgba(0, 212, 255, 0.3) 0%, transparent 30%);
}

.preset-item.drag-over-above::before {
  content: '';
  position: absolute;
  top: -2px;
  left: 0;
  right: 0;
  height: 3px;
  background: #00d4ff;
  border-radius: 2px;
  animation: pulse-line 0.6s ease-in-out infinite;
}

.preset-item.drag-over-below {
  background: linear-gradient(to top, rgba(0, 212, 255, 0.3) 0%, transparent 30%);
}

.preset-item.drag-over-below::after {
  content: '';
  position: absolute;
  bottom: -2px;
  left: 0;
  right: 0;
  height: 3px;
  background: #00d4ff;
  border-radius: 2px;
  animation: pulse-line 0.6s ease-in-out infinite;
}

@keyframes pulse-line {
  0%, 100% { opacity: 1; transform: scaleX(1); }
  50% { opacity: 0.7; transform: scaleX(0.98); }
}

/* Keyboard focus state */
.preset-item.focused,
.preset-item:focus {
  outline: none;
  box-shadow: 0 0 0 2px rgba(0, 212, 255, 0.5), 0 0 8px rgba(0, 212, 255, 0.3);
  border-color: #00d4ff;
  z-index: 1;
}

.preset-item:focus-visible {
  outline: 2px solid #00d4ff;
  outline-offset: 2px;
}

/* Keyboard hints */
.keyboard-hints {
  padding: 8px 12px;
  margin-bottom: 12px;
  background: rgba(0, 212, 255, 0.1);
  border: 1px dashed rgba(0, 212, 255, 0.3);
  border-radius: 6px;
  font-size: 11px;
  color: #a0a0a0;
  display: flex;
  align-items: center;
  gap: 8px;
}

.keyboard-hints span {
  opacity: 0.8;
}

/* Smooth reordering animation */
.preset-list {
  perspective: 500px;
}

.preset-item {
  transform-origin: center center;
  will-change: transform;
}

/* Hover enhancement during drag */
.preset-list.dragging .preset-item:not(.dragging):hover {
  background: #2a2a4a;
  transform: scale(1.01);
}

/* Drag handle cursor */
.preset-handle {
  cursor: grab;
}

.preset-handle:active {
  cursor: grabbing;
}
</style>
