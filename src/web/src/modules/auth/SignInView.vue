<script setup>
import { reactive } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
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
  <section class="grid flex-1 items-center gap-12 py-14 md:grid-cols-[1fr_.8fr] md:gap-20 md:px-[7%]" aria-labelledby="signin-title">
    <div>
      <div class="mb-7 h-1 w-14 bg-primary" aria-hidden="true"></div>
      <p class="text-xs font-bold tracking-widest text-muted-foreground uppercase">Canadian retirement planning</p>
      <h1 id="signin-title" class="mt-5 text-6xl leading-none font-semibold tracking-tighter sm:text-7xl">Welcome<br />back<span class="text-primary">.</span></h1>
      <p class="mt-4 text-muted-foreground">Sign in to continue to your Wellspent account.</p>
      <p class="mt-8 text-sm text-muted-foreground">One account for your planning</p>
    </div>
    <div class="w-full max-w-md">
      <h2 class="text-2xl font-semibold">Sign in</h2>
      <p class="mt-2 text-sm text-muted-foreground">Use your account details to continue.</p>
      <Alert v-if="error" variant="destructive" class="mt-4"><AlertDescription>{{ error }}</AlertDescription></Alert>
      <form v-if="config.local" class="mt-6" @submit.prevent="submitLocal">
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
    </div>
  </section>
</template>
