<script setup>
defineProps({
  // Words that may have names in them, marked by describeAdult.
  text: { type: String, required: true },
})
</script>

<template>
  <!-- Every second piece is a name. In bdi, it can't change the order of the words around it. -->
  <template v-for="(piece, at) in text.split(/[\u2068\u2069]/)" :key="at"><bdi v-if="at % 2">{{ piece }}</bdi><template v-else>{{ piece }}</template></template>
</template>
