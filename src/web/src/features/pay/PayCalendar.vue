<script setup>
import { computed } from 'vue'
import { MONTHS, formatDate } from '../household_profile/profile.js'
import { money } from './pay.js'

const props = defineProps({
  estimate: { type: Object, required: true },
  year: { type: Number, required: true },
})

const months = computed(() => {
  const byMonth = props.estimate.months.map(({ full }, index) => ({ name: MONTHS[index], full, pays: [] }))
  for (const pay of props.estimate.pays) byMonth[Number(pay.payday.slice(5, 7)) - 1].pays.push(pay)
  return byMonth
})
</script>

<template>
  <div class="flex min-w-0 flex-col gap-5">
    <h4 class="font-semibold">{{ estimate.count }} paydays in {{ year }}</h4>
    <section v-for="month in months" :key="month.name" class="flex flex-col gap-2 border-t pt-3">
      <h5 class="font-medium">{{ month.name }}</h5>
      <ul v-if="month.pays.length" class="flex flex-col divide-y">
        <li v-for="pay in month.pays" :key="pay.payday" class="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2 text-sm">
          <p>
            <time :datetime="pay.payday">{{ formatDate(pay.payday) }}</time>
            <span v-if="!pay.arrived" class="block text-muted-foreground">Not arrived yet</span>
          </p>
          <dl class="flex flex-wrap items-baseline gap-x-2 tabular-nums">
            <dt class="text-muted-foreground">Full pay</dt>
            <dd class="whitespace-nowrap">{{ money(pay.full) }}</dd>
          </dl>
        </li>
      </ul>
      <p v-else class="text-sm text-muted-foreground">No paydays</p>
      <dl class="flex flex-wrap justify-between gap-x-4 gap-y-1 text-sm font-medium tabular-nums">
        <dt>{{ month.name }} total · Full pay</dt>
        <dd class="whitespace-nowrap">{{ money(month.full) }}</dd>
      </dl>
    </section>
    <dl class="flex flex-wrap justify-between gap-x-4 gap-y-1 border-t pt-3 font-semibold tabular-nums">
      <dt>{{ year }} total · Full pay</dt>
      <dd class="whitespace-nowrap">{{ money(estimate.year_total.full) }}</dd>
    </dl>
  </div>
</template>
