<script setup>
import AppFooter from './AppFooter.vue'
import AppHeader from './AppHeader.vue'

defineProps({
  session: { type: Object, default: null },
  loading: Boolean,
  busy: Boolean,
})
const emit = defineEmits(['signOut'])
</script>

<template>
  <main class="mx-auto flex min-h-screen w-[calc(100%-2rem)] max-w-6xl flex-col sm:w-[calc(100%-4rem)]" :aria-busy="loading || busy">
    <AppHeader :session="session" :busy="busy" @sign-out="emit('signOut')" />
    <slot />
    <AppFooter />
  </main>
</template>
