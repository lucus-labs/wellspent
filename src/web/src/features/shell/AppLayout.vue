<script setup>
import { useTemplateRef } from 'vue'
import { Button } from '@/components/ui/button'
import AppFooter from './AppFooter.vue'
import AppHeader from './AppHeader.vue'

defineProps({
  session: { type: Object, default: null },
  loading: Boolean,
  busy: Boolean,
})
const emit = defineEmits(['signOut'])
const mainContent = useTemplateRef('mainContent')

// The server adds a <base> tag, so following "#main-content" could load another page.
function skipToContent() {
  mainContent.value.focus()
}
</script>

<template>
  <div class="relative mx-auto flex min-h-screen w-[calc(100%-2rem)] max-w-6xl flex-col sm:w-[calc(100%-4rem)]">
    <Button as="a" href="#main-content" class="absolute top-4 left-0 z-50 transition-none not-focus:sr-only" @click.prevent="skipToContent">Skip to content</Button>
    <AppHeader :session="session" :busy="busy" @sign-out="emit('signOut')" />
    <main id="main-content" ref="mainContent" tabindex="-1" class="flex flex-1 flex-col outline-none" :aria-busy="loading || busy">
      <slot />
    </main>
    <AppFooter />
  </div>
</template>
