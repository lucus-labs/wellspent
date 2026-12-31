<script setup>
import { Button } from '@/components/ui/button'

defineProps({
  session: { type: Object, default: null },
  busy: Boolean,
})
const emit = defineEmits(['signOut'])
</script>

<template>
  <header class="bg-brand-ink text-brand-paper">
    <div class="mx-auto flex min-h-[76px] w-[calc(100%-2rem)] max-w-[1192px] items-center justify-between gap-4 sm:w-[calc(100%-4rem)]">
      <a class="flex shrink-0 flex-col whitespace-nowrap no-underline" href="./" aria-label="Wellspent home">
        <span class="text-xl font-bold tracking-tight">Wellspent</span>
        <span class="text-[0.625rem] font-semibold tracking-[0.16em] text-brand-muted uppercase">Household planning</span>
      </a>
      <div v-if="session" class="flex min-w-0 items-center gap-3">
        <span class="max-w-32 truncate text-sm text-brand-paper/80" :title="session.user.username">{{ session.user.username }}</span>
        <Button class="text-brand-paper hover:bg-white/10 hover:text-brand-paper focus-visible:border-brand-paper focus-visible:ring-brand-paper/50" variant="ghost" type="button" :disabled="busy" @click="emit('signOut')">Sign out</Button>
      </div>
      <span v-else class="hidden text-sm text-brand-paper/80 sm:block">Canadian household planning</span>
    </div>
  </header>
</template>
