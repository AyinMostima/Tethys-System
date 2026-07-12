<script setup lang="ts">
/**
 * LanguageSwitcher - Language Toggle Component
 * 
 * Dropdown for switching between Chinese and English.
 */
import { ref, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { setLocale } from '@/i18n'

const { locale } = useI18n()
const showDropdown = ref(false)

const languages = [
  { code: 'zh-CN', label: '中文', flag: '🇨🇳' },
  { code: 'en-US', label: 'English', flag: '🇺🇸' }
]

const currentLang = computed(() => {
  return languages.find(l => l.code === locale.value) || languages[0]
})

function selectLanguage(code: 'zh-CN' | 'en-US') {
  setLocale(code)
  showDropdown.value = false
}

function toggleDropdown() {
  showDropdown.value = !showDropdown.value
}
</script>

<template>
  <div class="language-switcher" @click.stop>
    <button class="lang-btn" @click="toggleDropdown" :title="currentLang.label">
      <span class="lang-flag">{{ currentLang.flag }}</span>
      <span class="lang-code">{{ currentLang.code.split('-')[0].toUpperCase() }}</span>
      <svg class="chevron" :class="{ open: showDropdown }" viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
        <polyline points="6 9 12 15 18 9" />
      </svg>
    </button>
    
    <Transition name="dropdown">
      <div v-if="showDropdown" class="lang-dropdown">
        <button 
          v-for="lang in languages" 
          :key="lang.code"
          class="lang-option"
          :class="{ active: locale === lang.code }"
          @click="selectLanguage(lang.code as 'zh-CN' | 'en-US')"
        >
          <span class="lang-flag">{{ lang.flag }}</span>
          <span class="lang-label">{{ lang.label }}</span>
        </button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.language-switcher {
  position: relative;
}

.lang-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  background: transparent;
  border: 1px solid var(--border, #334155);
  border-radius: 4px;
  color: var(--text-dim, #94a3b8);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.2s;
}

.lang-btn:hover {
  border-color: var(--yellow, #facc15);
  color: var(--text, #f1f5f9);
}

.lang-flag {
  font-size: 14px;
}

.lang-code {
  font-weight: 600;
}

.chevron {
  transition: transform 0.2s;
}

.chevron.open {
  transform: rotate(180deg);
}

.lang-dropdown {
  position: absolute;
  top: calc(100% + 4px);
  right: 0;
  min-width: 120px;
  background: var(--bg-secondary, #1e293b);
  border: 1px solid var(--border, #334155);
  border-radius: 6px;
  overflow: hidden;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
  z-index: 1000;
}

.lang-option {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 10px 12px;
  background: transparent;
  border: none;
  color: var(--text-dim, #94a3b8);
  font-size: 12px;
  text-align: left;
  cursor: pointer;
  transition: background 0.2s;
}

.lang-option:hover {
  background: rgba(250, 204, 21, 0.1);
  color: var(--text, #f1f5f9);
}

.lang-option.active {
  background: rgba(250, 204, 21, 0.15);
  color: var(--yellow, #facc15);
}

.lang-label {
  font-weight: 500;
}

/* Dropdown animation */
.dropdown-enter-active,
.dropdown-leave-active {
  transition: opacity 0.15s, transform 0.15s;
}

.dropdown-enter-from,
.dropdown-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}
</style>
