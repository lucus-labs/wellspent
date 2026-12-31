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
  <div class="relative flex min-h-screen flex-col">
    <Button as="a" href="#main-content" class="absolute top-2 left-4 z-50 transition-none not-focus:sr-only" @click.prevent="skipToContent">Skip to content</Button>
    <AppHeader :session="session" :busy="busy" @sign-out="emit('signOut')" />
    <slot name="navigation" />
    <main id="main-content" ref="mainContent" tabindex="-1" class="mx-auto flex w-[calc(100%-2rem)] max-w-[1192px] flex-1 flex-col outline-none sm:w-[calc(100%-4rem)]" :aria-busy="loading || busy">
      <slot />
    </main>
    <AppFooter />
  </div>
</template>
