<script setup>
import { reactive } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldSeparator } from '@/components/ui/field'
import { Input } from '@/components/ui/input'

const props = defineProps({
  config: { type: Object, required: true },
  busy: Boolean,
  error: { type: String, default: '' },
  signIn: { type: Function, required: true },
  // Off when there's a message above the form, because focusing Username would scroll it out of view.
  autofocus: Boolean,
})
const emit = defineEmits(['oidc'])
const loginForm = reactive({ username: '', password: '' })

async function submitLocal() {
  if (await props.signIn({ username: loginForm.username.trim(), password: loginForm.password })) loginForm.password = ''
}
</script>

<template>
  <section class="grid flex-1 items-start gap-8 py-10 md:grid-cols-[minmax(0,1fr)_minmax(20rem,0.8fr)] md:items-center md:gap-16" aria-labelledby="welcome-title">
    <div class="max-w-xl">
      <h1 id="welcome-title" class="text-4xl font-semibold tracking-tight sm:text-5xl">Welcome back</h1>
      <p class="mt-4 max-w-prose text-muted-foreground">Manage the household profile, pay, and spending saved in Wellspent.</p>
    </div>
    <Card class="w-full max-w-xl">
      <CardHeader>
        <CardTitle><h2 id="signin-title">Sign in</h2></CardTitle>
        <CardDescription>Use your account details to continue.</CardDescription>
      </CardHeader>
      <CardContent>
        <Alert v-if="error" variant="destructive" class="mb-4"><AlertDescription>{{ error }}</AlertDescription></Alert>
        <form v-if="config.local" @submit.prevent="submitLocal">
          <FieldGroup>
            <Field>
              <FieldLabel for="login-username">Username</FieldLabel>
              <Input id="login-username" v-model="loginForm.username" name="username" autocomplete="username" required :autofocus="autofocus" />
            </Field>
            <Field>
              <FieldLabel for="login-password">Password</FieldLabel>
              <Input id="login-password" v-model="loginForm.password" name="password" type="password" autocomplete="current-password" required />
            </Field>
            <Button type="submit" :disabled="busy">{{ busy ? 'Signing in…' : 'Sign in' }}</Button>
            <FieldDescription>
              Password sign-in has no second factor, so a stolen password is enough to get in.
              Use a long password you don’t use anywhere else<template v-if="config.oidc">, or use your identity provider if it has multi-factor sign-in</template>.
            </FieldDescription>
          </FieldGroup>
        </form>
        <FieldSeparator v-if="config.local && config.oidc" class="my-6">or</FieldSeparator>
        <div v-if="config.oidc" class="flex flex-col gap-3">
          <Button variant="outline" type="button" :disabled="busy" @click="emit('oidc', 'api/auth/oidc/start')">Continue with identity provider</Button>
          <Button variant="link" type="button" :disabled="busy" @click="emit('oidc', 'api/auth/oidc/access/start')">Request access with identity provider</Button>
        </div>
        <Alert v-if="!config.local && !config.oidc" variant="destructive" class="mt-4"><AlertDescription>No sign-in method is currently available. Contact your administrator.</AlertDescription></Alert>
        <p class="mt-6 text-sm text-muted-foreground">Need access? Ask your Wellspent administrator to set up an account.</p>
      </CardContent>
    </Card>
  </section>
</template>
