<script setup>
import { reactive } from 'vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldDescription, FieldGroup, FieldLabel } from '@/components/ui/field'
import { Input } from '@/components/ui/input'

const props = defineProps({
  config: { type: Object, required: true },
  busy: Boolean,
  mustChangePassword: Boolean,
  changePassword: { type: Function, required: true },
})
const emit = defineEmits(['oidc'])
const passwordForm = reactive({ current_password: '', new_password: '', confirm_password: '' })

async function submitPassword() {
  if (await props.changePassword({ ...passwordForm })) {
    passwordForm.current_password = ''
    passwordForm.new_password = ''
    passwordForm.confirm_password = ''
  }
}
</script>

<template>
  <Alert v-if="mustChangePassword" class="mt-7" role="status">
    <AlertTitle>Choose a new password to continue.</AlertTitle>
    <AlertDescription>Your administrator set a temporary password for this account.</AlertDescription>
  </Alert>
  <div class="mt-8 grid items-start gap-5 md:grid-cols-2">
    <Card v-if="config.local">
      <CardHeader>
        <CardTitle><h2 id="password-title">{{ mustChangePassword ? 'Set a new password' : 'Change password' }}</h2></CardTitle>
        <CardDescription>Use a long, unique passphrase that you don’t use elsewhere. Changing it signs out all active sessions, including this one.</CardDescription>
      </CardHeader>
      <CardContent>
        <form aria-labelledby="password-title" @submit.prevent="submitPassword">
          <FieldGroup>
            <Field>
              <FieldLabel for="current-password">Current password</FieldLabel>
              <Input id="current-password" v-model="passwordForm.current_password" type="password" name="current_password" autocomplete="current-password" required />
            </Field>
            <Field>
              <FieldLabel for="new-password">New password</FieldLabel>
              <Input id="new-password" v-model="passwordForm.new_password" type="password" name="new_password" autocomplete="new-password" minlength="15" maxlength="128" required />
              <FieldDescription>Use at least 15 characters.</FieldDescription>
            </Field>
            <Field>
              <FieldLabel for="confirm-password">Confirm new password</FieldLabel>
              <Input id="confirm-password" v-model="passwordForm.confirm_password" type="password" name="confirm_password" autocomplete="new-password" minlength="15" maxlength="128" required />
            </Field>
            <Button class="self-start" type="submit" :disabled="busy">{{ busy ? 'Saving…' : 'Update password' }}</Button>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
    <Card v-if="config.oidc && !mustChangePassword">
      <CardHeader>
        <CardTitle><h2>Connect an identity</h2></CardTitle>
        <CardDescription>Prove control of an identity provider account to request a link to your Wellspent account.</CardDescription>
      </CardHeader>
      <CardContent>
        <Button variant="outline" type="button" :disabled="busy" @click="emit('oidc', 'api/auth/oidc/link/start')">Start identity linking</Button>
      </CardContent>
    </Card>
  </div>
</template>
