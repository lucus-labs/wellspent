<script setup>
import { ref } from 'vue'
import { Button } from '@/components/ui/button'
import onLight from './logo-on-light.svg'
import onDark from './logo-on-dark.svg'

defineProps({
  session: { type: Object, default: null },
  busy: Boolean,
})
const emit = defineEmits(['signOut'])
const logoFailed = ref(false)
</script>

<template>
  <header class="border-b border-border bg-brand-paper text-brand-ink dark:border-transparent dark:bg-brand-ink dark:text-brand-paper">
    <div class="mx-auto flex min-h-[76px] w-[calc(100%-2rem)] max-w-[1192px] items-center justify-between gap-4 sm:w-[calc(100%-4rem)]">
      <a class="flex shrink-0 whitespace-nowrap no-underline" href="./" aria-label="Wellspent home">
        <span v-if="logoFailed" class="text-xl font-bold tracking-tight">Wellspent</span>
        <picture v-else>
          <source media="(prefers-color-scheme: dark)" :srcset="onDark">
          <img class="block h-9 w-auto" :src="onLight" alt="" width="172" height="36" @error="logoFailed = true">
        </picture>
      </a>
      <div v-if="session" class="flex min-w-0 items-center gap-3">
        <span class="max-w-32 truncate text-sm text-brand-ink/80 dark:text-brand-paper/80" :title="session.user.username">{{ session.user.username }}</span>
        <Button class="text-brand-ink hover:bg-brand-ink/10 hover:text-brand-ink focus-visible:border-brand-ink focus-visible:ring-brand-ink/50 dark:text-brand-paper dark:hover:bg-white/10 dark:hover:text-brand-paper dark:focus-visible:border-brand-paper dark:focus-visible:ring-brand-paper/50" variant="ghost" type="button" :disabled="busy" @click="emit('signOut')">Sign out</Button>
      </div>
    </div>
  </header>
</template>
