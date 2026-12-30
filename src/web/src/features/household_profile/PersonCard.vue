<script setup>
import { PencilIcon, UserRoundIcon } from '@lucide/vue'
import { computed, useTemplateRef } from 'vue'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ROLES, withoutControls } from './naming.js'
import PersonDetails from './PersonDetails.vue'
import PersonForm from './PersonForm.vue'
import RemovalQuestion from './RemovalQuestion.vue'

const props = defineProps({
  // 'first' or 'second', as in the saved profile.
  adult: { type: String, required: true },
  // What to call them, from describeAdult.
  who: { type: Object, required: true },
  // What's saved for them, or null when that isn't known.
  details: { type: Object, default: null },
  // Null while their details are only shown.
  form: { type: Object, default: null },
  results: { type: Object, required: true },
  running: Boolean,
  asking: Boolean,
  someoneElseAdded: Boolean,
})
const emit = defineEmits(['edit', 'enter', 'save', 'cancel', 'ask', 'keep', 'remove'])

const heading = useTemplateRef('heading')
const editButton = useTemplateRef('editButton')
const removeButton = useTemplateRef('removeButton')
const personForm = useTemplateRef('personForm')
const question = useTemplateRef('question')

const titleId = computed(() => `${props.adult}-adult-title`)
const adding = computed(() => Boolean(props.form?.adding))
const canChange = computed(() => !props.form && !props.asking)
// Only true when it's known. While it isn't, a name may have been saved.
const hasNoName = computed(() => Boolean(props.details) && !props.who.name)
const dimmed = computed(() => (props.running ? 'true' : undefined))

// Focuses 'name' or 'remove', or else the part of the card that matters most right now.
function focus(place) {
  if (place === 'name') personForm.value.focusName()
  else if (place === 'remove') removeButton.value.$el.focus()
  else (question.value ?? editButton.value?.$el ?? heading.value).focus()
}

function showError(options) {
  if (question.value) question.value.showError()
  else personForm.value?.showError(options)
}

defineExpose({ focus, showError })
</script>

<template>
  <Card role="group" :aria-labelledby="titleId">
    <CardHeader>
      <CardTitle class="min-w-0">
        <h3 :id="titleId" ref="heading" tabindex="-1" class="flex min-h-7 flex-wrap items-center gap-x-2 gap-y-1 outline-none">
          <template v-if="adding">Add another adult</template>
          <template v-else>
            <span v-if="who.name || hasNoName" class="min-w-0 break-words" :class="{ 'text-muted-foreground': hasNoName }"><bdi v-if="who.name">{{ who.name }}</bdi><template v-else>No name yet</template></span>
            {{ ' ' }}
            <Badge v-if="who.title" as="span" :variant="adult === 'first' ? 'secondary' : 'outline'">
              <UserRoundIcon v-if="adult === 'first'" data-icon="inline-start" aria-hidden="true" />{{ who.title }}
            </Badge>
          </template>
        </h3>
      </CardTitle>
      <CardAction v-if="canChange" class="row-span-1">
        <Button ref="editButton" class="aria-disabled:opacity-50" variant="outline" size="sm" type="button" :aria-label="withoutControls(`Edit details for ${who.label}`)" :aria-disabled="dimmed" @click="emit('edit')">
          <PencilIcon data-icon="inline-start" aria-hidden="true" />Edit
        </Button>
      </CardAction>
    </CardHeader>
    <CardContent class="flex flex-col gap-4">
      <template v-if="form">
        <p v-if="adding">Adding someone here doesn't give them an account to sign in with.</p>
        <PersonForm
          ref="personForm"
          :adult="adult"
          :label="adding ? ROLES.adding : who.label"
          :title-id="titleId"
          :entered="form.entered"
          :errors="results"
          :compare-with="results.compare && !adding ? details : null"
          :running="running"
          :adding="adding"
          :someone-else-added="someoneElseAdded"
          @enter="emit('enter', $event)"
          @save="emit('save')"
          @cancel="emit('cancel')"
        />
      </template>
      <template v-else>
        <div v-if="details" class="flex flex-wrap items-end justify-between gap-x-2 gap-y-3">
          <PersonDetails :details="details" />
          <!-- The owner can't be removed. -->
          <Button v-if="adult === 'second' && canChange" ref="removeButton" class="-mb-1 ml-auto text-muted-foreground aria-disabled:opacity-50" variant="ghost" size="sm" type="button" :aria-label="withoutControls(`Remove ${who.withRole}`)" :aria-disabled="dimmed" @click="emit('ask')">Remove</Button>
        </div>
        <RemovalQuestion v-if="asking" ref="question" :who="who" :has-no-name="hasNoName" :error="results.removal" :running="running" @cancel="emit('keep')" @remove="emit('remove')" />
      </template>
    </CardContent>
  </Card>
</template>
