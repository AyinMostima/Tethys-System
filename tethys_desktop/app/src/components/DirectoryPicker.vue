<script setup lang="ts">
/**
 * DirectoryPicker Component
 * 
 * Path input with backend validation and native folder picker.
 * Shows validation status and audio file count for audio directories.
 */
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'

const { t } = useI18n()

interface Props {
  modelValue: string
  label: string
  placeholder?: string
  type?: 'audio' | 'output' | 'any'
  disabled?: boolean
}

interface ValidationResult {
  valid: boolean
  exists: boolean
  readable: boolean
  writable: boolean
  audioCount?: number
  message?: string
}

const props = withDefaults(defineProps<Props>(), {
  placeholder: 'Enter path...',
  type: 'any',
  disabled: false
})

const emit = defineEmits<{
  'update:modelValue': [value: string]
  'validated': [result: ValidationResult]
}>()

const localPath = ref(props.modelValue)
const isValidating = ref(false)
const isBrowsing = ref(false)
const validationResult = ref<ValidationResult | null>(null)

// Sync with parent
watch(() => props.modelValue, (val) => {
  localPath.value = val
})

watch(localPath, (val) => {
  emit('update:modelValue', val)
  // Clear validation when path changes
  validationResult.value = null
})

// Browse for folder using native dialog
async function browseFolder() {
  isBrowsing.value = true
  
  try {
    const response = await api.browseFolder(
      localPath.value || undefined,
      props.type === 'audio' ? 'Select Audio Directory' : 'Select Output Directory'
    )
    
    if (response.data?.selected && response.data.path) {
      localPath.value = response.data.path
      // Auto-validate after selection
      await validatePath()
    }
  } catch (e) {
    console.error('Browse folder error:', e)
  } finally {
    isBrowsing.value = false
  }
}

async function validatePath() {
  if (!localPath.value.trim()) {
    validationResult.value = {
      valid: false,
      exists: false,
      readable: false,
      writable: false,
      message: 'Path cannot be empty'
    }
    return
  }

  isValidating.value = true
  
  try {
    const response = await api.validatePath(localPath.value)
    
    if (response.data) {
      const data = response.data
      let valid = false
      let message = ''
      let audioCount: number | undefined

      if (props.type === 'audio') {
        // For audio directories, check if readable and has audio files
        if (!data.exists) {
          message = 'Directory does not exist'
        } else if (!data.is_directory) {
          message = 'Path is not a directory'
        } else if (!data.is_readable) {
          message = 'Cannot read directory'
        } else {
          // Count audio files
          const audioResponse = await api.listAudioFiles(localPath.value)
          if (audioResponse.data) {
            audioCount = audioResponse.data.count
            if (audioCount === 0) {
              message = 'No audio files found'
            } else {
              valid = true
              message = `${audioCount} audio files found`
            }
          }
        }
      } else if (props.type === 'output') {
        // For output directories, check if writable
        if (!data.is_writable && !data.parent_exists) {
          message = 'Cannot create directory at this path'
        } else {
          valid = true
          message = data.exists ? 'Directory exists' : 'Directory will be created'
        }
      } else {
        valid = data.exists
        message = data.exists ? 'Path exists' : 'Path does not exist'
      }

      validationResult.value = {
        valid,
        exists: data.exists,
        readable: data.is_readable,
        writable: data.is_writable,
        audioCount,
        message
      }
    } else {
      validationResult.value = {
        valid: false,
        exists: false,
        readable: false,
        writable: false,
        message: response.error || 'Validation failed'
      }
    }
  } catch (e) {
    validationResult.value = {
      valid: false,
      exists: false,
      readable: false,
      writable: false,
      message: 'Network error during validation'
    }
  } finally {
    isValidating.value = false
    if (validationResult.value) {
      emit('validated', validationResult.value)
    }
  }
}

// Validate on blur
function handleBlur() {
  if (localPath.value.trim()) {
    validatePath()
  }
}
</script>

<template>
  <div class="directory-picker">
    <label class="picker-label">{{ label }}</label>
    
    <div class="picker-input-row">
      <input
        v-model="localPath"
        type="text"
        class="picker-input"
        :placeholder="placeholder"
        :disabled="disabled"
        @blur="handleBlur"
        @keyup.enter="validatePath"
      />
      
      <button 
        class="browse-btn"
        :disabled="disabled || isBrowsing"
        @click="browseFolder"
        title="Browse for folder"
      >
        <span v-if="isBrowsing" class="spinner"></span>
        <span v-else>{{ t('actions.browse') }}</span>
      </button>
      
      <button 
        class="validate-btn"
        :disabled="disabled || isValidating || !localPath.trim()"
        @click="validatePath"
      >
        <span v-if="isValidating" class="spinner"></span>
        <span v-else>{{ t('actions.validate') }}</span>
      </button>
    </div>

    <!-- Validation Status -->
    <div v-if="validationResult" class="validation-status" :class="{ 
      'status-valid': validationResult.valid,
      'status-invalid': !validationResult.valid 
    }">
      <span class="status-icon">{{ validationResult.valid ? '[OK]' : '[X]' }}</span>
      <span class="status-message">{{ validationResult.message }}</span>
    </div>
  </div>
</template>

<style scoped>
.directory-picker {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.picker-label {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.picker-input-row {
  display: flex;
  gap: 0.5rem;
}

.picker-input {
  flex: 1;
  padding: 0.75rem 1rem;
  background: var(--surface-secondary, #1e293b);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  color: var(--text-primary, #f1f5f9);
  font-family: 'Consolas', 'Monaco', monospace;
  font-size: 0.9rem;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.picker-input:focus {
  outline: none;
  border-color: var(--accent-primary, #facc15);
  box-shadow: 0 0 0 2px rgba(250, 204, 21, 0.2);
}

.picker-input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.validate-btn {
  padding: 0.75rem 1.25rem;
  background: var(--accent-primary, #facc15);
  color: var(--bg-primary, #0f172a);
  border: none;
  border-radius: 6px;
  font-weight: 600;
  font-size: 0.85rem;
  cursor: pointer;
  transition: opacity 0.2s, transform 0.1s;
  min-width: 90px;
}

.validate-btn:hover:not(:disabled) {
  opacity: 0.9;
}

.validate-btn:active:not(:disabled) {
  transform: scale(0.98);
}

.validate-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.browse-btn {
  padding: 0.75rem 1rem;
  background: var(--surface-secondary, #374151);
  color: var(--text-primary, #f1f5f9);
  border: 1px solid var(--border-color, #4b5563);
  border-radius: 6px;
  font-weight: 500;
  font-size: 0.85rem;
  cursor: pointer;
  transition: background 0.2s, border-color 0.2s;
  min-width: 80px;
}

.browse-btn:hover:not(:disabled) {
  background: var(--surface-hover, #4b5563);
  border-color: var(--accent-primary, #facc15);
}

.browse-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.spinner {
  display: inline-block;
  width: 14px;
  height: 14px;
  border: 2px solid currentColor;
  border-top-color: transparent;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.validation-status {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.5rem 0.75rem;
  border-radius: 4px;
  font-size: 0.85rem;
}

.status-valid {
  background: rgba(34, 197, 94, 0.1);
  color: #22c55e;
}

.status-invalid {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
}

.status-icon {
  font-weight: bold;
}
</style>
