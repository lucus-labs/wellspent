<script setup>
import { Button } from '@/components/ui/button'

defineProps({
  items: { type: Array, required: true },
  current: { type: String, required: true },
})
const emit = defineEmits(['select'])
</script>

<template>
  <nav class="border-b bg-card" aria-label="Main">
    <div class="mx-auto flex min-h-[58px] w-[calc(100%-2rem)] max-w-[1192px] flex-wrap items-stretch gap-x-6 sm:w-[calc(100%-4rem)]">
      <Button
        v-for="item in items"
        :key="item.id"
        class="h-[58px] min-h-12 rounded-none border-b-2 bg-transparent px-1 text-sm hover:bg-transparent"
        :class="current === item.id ? 'border-b-brand-green font-semibold text-foreground' : 'border-b-transparent text-muted-foreground hover:text-foreground'"
        variant="ghost"
        type="button"
        :aria-current="current === item.id ? 'page' : undefined"
        @click="emit('select', item.id)"
      >{{ item.label }}</Button>
    </div>
  </nav>
</template>
