<script setup>
import { Button } from '@/components/ui/button'

defineProps({
  session: { type: Object, default: null },
  busy: Boolean,
})
const emit = defineEmits(['signOut'])
</script>

<template>
  <header class="flex h-20 items-center justify-between gap-3 border-b">
    <a class="shrink-0 whitespace-nowrap text-xl font-bold tracking-tighter text-foreground no-underline" href="./" aria-label="Wellspent home">wellspent<span class="text-primary">.</span></a>
    <div v-if="session" class="flex min-w-0 items-center gap-3">
      <span class="max-w-32 truncate text-sm text-muted-foreground" :title="session.user.username">{{ session.user.username }}</span>
      <Button variant="ghost" type="button" :disabled="busy" @click="emit('signOut')">Sign out</Button>
    </div>
    <span v-else class="text-sm text-muted-foreground">Canadian retirement planning</span>
  </header>
</template>
