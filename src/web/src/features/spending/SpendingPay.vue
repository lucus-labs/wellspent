<script setup>
import { computed } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import NamedText from '../household_profile/NamedText.vue'
import { describeAdult } from '../household_profile/naming.js'
import { dayName, money } from './spending.js'

const props = defineProps({ page: { type: Object, required: true }, monthName: { type: String, required: true } })
const year = computed(() => props.page.month.slice(0, 4))
const adults = computed(() => {
  const [owner, other] = props.page.adults ?? []
  const profile = { name: owner?.name ?? '', second_adult: other ? { name: other.name ?? '' } : null }
  return (props.page.adults ?? []).map((adult) => ({
    adult,
    who: describeAdult(adult.role === 'owner' ? 'first' : 'second', profile),
  }))
})

// Says in words what each adult's pay is, so nothing depends on colour or position.
function why(adult) {
  if (adult.state === 'not_entered') return `pay isn't entered for ${year.value}`
  if (adult.state === 'out_of_range') return "pay can't be estimated because of age"
  if (adult.state === 'no_salary') return 'no salary this year'
  return adult.pays.length ? '' : `no pay in ${props.monthName}`
}
</script>

<template>
  <section class="flex min-w-0 flex-col gap-3" aria-labelledby="spending-pay-title">
    <h3 id="spending-pay-title" class="font-semibold">Pay that arrived, {{ monthName }}</h3>
    <Alert v-if="page.pay_error" role="alert" variant="destructive">
      <AlertDescription>Pay can't be loaded.</AlertDescription>
    </Alert>
    <template v-else>
      <p role="status" class="[overflow-wrap:anywhere]">
        Pay that arrived: <span class="tabular-nums">{{ money(page.arrived_total) }}</span>, before anything comes off.
      </p>
      <p v-if="!page.month_over">This month isn't over. Pay that hasn't arrived yet isn't counted.</p>
      <ul class="flex min-w-0 flex-col gap-3">
        <li v-for="{ adult, who } in adults" :key="adult.role" class="min-w-0 rounded-lg border p-3 [overflow-wrap:anywhere]">
          <p class="font-medium">
            <NamedText :text="who.start" /><template v-if="why(adult)">: {{ why(adult) }}.</template>
          </p>
          <p v-if="why(adult) && adult.state !== 'estimated'" class="text-muted-foreground">Nothing is counted for this adult.</p>
          <ul v-if="adult.pays.length" class="mt-1 flex flex-col gap-1">
            <li v-for="(pay, at) in adult.pays" :key="`${at}-${pay.payday}`">
              {{ dayName(pay.payday) }}: <span class="tabular-nums">{{ money(pay.amount) }}</span>, {{ pay.arrived ? 'arrived' : 'not arrived' }}
            </li>
          </ul>
        </li>
      </ul>
    </template>
  </section>
</template>
