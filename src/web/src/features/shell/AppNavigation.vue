<script setup>
import { Button } from '@/components/ui/button'

defineProps({
  items: { type: Array, required: true },
  current: { type: String, required: true },
})
const emit = defineEmits(['select'])
</script>

<template>
  <nav class="flex gap-2" aria-label="Account sections">
    <Button
      v-for="item in items"
      :key="item.id"
      :variant="current === item.id ? 'secondary' : 'ghost'"
      type="button"
      :aria-current="current === item.id ? 'page' : undefined"
      @click="emit('select', item.id)"
    >{{ item.label }}</Button>
  </nav>
</template>
