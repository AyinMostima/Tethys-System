<script setup lang="ts">
import { onMounted, ref } from 'vue'
import splashIcon from '@/assets/tethys_splash_icon.png'

const emit = defineEmits<{
  complete: []
}>()

// Animation state
const logoVisible = ref(false)
const brandVisible = ref(false)
const quoteChineseVisible = ref(false)
const quoteEnglishVisible = ref(false)
const fadeOut = ref(false)

onMounted(() => {
  // Sequential animation timeline
  setTimeout(() => { logoVisible.value = true }, 100)
  setTimeout(() => { brandVisible.value = true }, 800)
  setTimeout(() => { quoteChineseVisible.value = true }, 1600)
  setTimeout(() => { quoteEnglishVisible.value = true }, 2200)
  
  // Start fade out
  setTimeout(() => { fadeOut.value = true }, 4000)
  
  // Complete and hide splash
  setTimeout(() => { emit('complete') }, 4800)
})
</script>

<template>
  <div class="splash-screen" :class="{ 'fade-out': fadeOut }">
    <!-- Background with subtle gradient -->
    <div class="splash-bg"></div>
    
    <!-- Main content container -->
    <div class="splash-content">
      <!-- Logo -->
      <div class="logo-container" :class="{ visible: logoVisible }">
        <img :src="splashIcon" alt="Tethys" class="splash-logo" />
      </div>
      
      <!-- Brand name -->
      <div class="brand-container" :class="{ visible: brandVisible }">
        <h1 class="brand-text">TETHYS</h1>
        <h2 class="brand-subtext">SYSTEM</h2>
      </div>
      
      <!-- Quotes -->
      <div class="quotes-container">
        <p class="quote quote-chinese" :class="{ visible: quoteChineseVisible }">
          縛碎為一，揭真於光。
        </p>
        <p class="quote quote-english" :class="{ visible: quoteEnglishVisible }">
          Unity from Chaos. Truth in Radiance.
        </p>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Main container */
.splash-screen {
  position: fixed;
  inset: 0;
  z-index: 9999;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #000000;
  transition: opacity 0.8s cubic-bezier(0.4, 0, 0.2, 1);
}

.splash-screen.fade-out {
  opacity: 0;
}

/* Subtle background gradient for depth */
.splash-bg {
  position: absolute;
  inset: 0;
  background: radial-gradient(
    ellipse 80% 50% at 50% 50%,
    rgba(30, 20, 10, 0.4) 0%,
    rgba(0, 0, 0, 1) 70%
  );
}

/* Content container */
.splash-content {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 24px;
}

/* Logo animation */
.logo-container {
  opacity: 0;
  transform: scale(0.85);
  transition: all 1.2s cubic-bezier(0.16, 1, 0.3, 1);
}

.logo-container.visible {
  opacity: 1;
  transform: scale(1);
}

.splash-logo {
  width: 260px;
  height: 260px;
  object-fit: contain;
  filter: drop-shadow(0 0 40px rgba(212, 175, 55, 0.2));
}

/* Brand text styling */
.brand-container {
  text-align: center;
  opacity: 0;
  transform: translateY(15px);
  transition: all 0.9s cubic-bezier(0.16, 1, 0.3, 1);
}

.brand-container.visible {
  opacity: 1;
  transform: translateY(0);
}

.brand-text {
  margin: 0;
  font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
  font-size: 64px;
  font-weight: 700;
  letter-spacing: 20px;
  text-indent: 20px;
  color: #D4AF37;
  text-shadow: 0 2px 24px rgba(212, 175, 55, 0.35);
}

.brand-subtext {
  margin: 8px 0 0 0;
  font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
  font-size: 32px;
  font-weight: 400;
  letter-spacing: 18px;
  text-indent: 18px;
  color: #8B4513;
  text-shadow: 0 1px 12px rgba(139, 69, 19, 0.35);
}

/* Quotes container */
.quotes-container {
  margin-top: 40px;
  text-align: center;
}

.quote {
  margin: 0;
  opacity: 0;
  transform: translateY(12px);
  transition: all 0.8s cubic-bezier(0.16, 1, 0.3, 1);
}

.quote.visible {
  opacity: 1;
  transform: translateY(0);
}

.quote-chinese {
  font-family: 'PMingLiU', 'Microsoft JhengHei', 'Noto Serif CJK TC', serif;
  font-size: 26px;
  font-weight: 400;
  letter-spacing: 6px;
  color: #C9A227;
}

.quote-english {
  margin-top: 16px;
  font-family: 'Georgia', 'Times New Roman', serif;
  font-size: 18px;
  font-weight: 400;
  font-style: italic;
  letter-spacing: 3px;
  color: rgba(201, 162, 39, 0.75);
}
</style>
