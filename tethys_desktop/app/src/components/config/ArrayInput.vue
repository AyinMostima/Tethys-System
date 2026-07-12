<script setup lang="ts">
/**
 * ArrayInput Component
 *
 * Handles editing of array-type configuration parameters.
 * Supports numeric and string arrays with add/remove functionality.
 */
import { ref, watch } from 'vue'

interface Props {
  modelValue: any[]
  itemType?: 'number' | 'string'
  label?: string
  disabled?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  itemType: 'number',
  disabled: false
})

const emit = defineEmits<{
  'update:modelValue': [value: any[]]
}>()

const localItems = ref<any[]>([...props.modelValue])

watch(() => props.modelValue, (newVal) => {
  localItems.value = [...newVal]
}, { deep: true })

function parseItem(value: string): any {
  if (props.itemType === 'number') {
    const num = parseFloat(value)
    return isNaN(num) ? 0 : num
  }
  return value
}

function updateItem(index: number, value: string) {
  localItems.value[index] = parseItem(value)
  emit('update:modelValue', [...localItems.value])
}

function addItem() {
  const defaultValue = props.itemType === 'number' ? 0 : ''
  localItems.value.push(defaultValue)
  emit('update:modelValue', [...localItems.value])
}

function removeItem(index: number) {
  if (localItems.value.length > 0) {
    localItems.value.splice(index, 1)
    emit('update:modelValue', [...localItems.value])
  }
}
</script>

<template>
  <div class="array-input">
    <label v-if="label" class="array-label">{{ label }}</label>

    <div class="array-items">
      <div
        v-for="(item, index) in localItems"
        :key="index"
        class="array-item"
      >
        <input
          :type="itemType === 'number' ? 'number' : 'text'"
          :value="item"
          :disabled="disabled"
          class="array-item-input"
          @input="updateItem(index, ($event.target as HTMLInputElement).value)"
        />

        <button
          type="button"
          class="remove-btn"
          :disabled="disabled || localItems.length === 0"
          @click="removeItem(index)"
        >
          &times;
        </button>
      </div>

      <button
        type="button"
        class="add-btn"
        :disabled="disabled"
        @click="addItem"
      >
        + Add Item
      </button>
    </div>
  </div>
</template>

<style scoped>
.array-input {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.array-label {
  font-size: 0.75rem;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.array-items {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.array-item {
  display: flex;
  gap: 0.5rem;
  align-items: center;
}

.array-item-input {
  flex: 1;
  padding: 0.5rem 0.75rem;
  background: var(--bg-primary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.85rem;
}

.array-item-input:focus {
  outline: none;
  border-color: var(--accent-primary, #facc15);
}

.array-item-input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.remove-btn {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(239, 68, 68, 0.2);
  border: 1px solid rgba(239, 68, 68, 0.4);
  border-radius: 4px;
  color: #fca5a5;
  cursor: pointer;
  transition: all 0.2s;
}

.remove-btn:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.3);
}

.remove-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.add-btn {
  padding: 0.5rem 1rem;
  background: rgba(74, 222, 128, 0.2);
  border: 1px solid rgba(74, 222, 128, 0.4);
  border-radius: 4px;
  color: #86efac;
  cursor: pointer;
  transition: all 0.2s;
  font-size: 0.85rem;
}

.add-btn:hover:not(:disabled) {
  background: rgba(74, 222, 128, 0.3);
}

.add-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
