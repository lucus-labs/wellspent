<script setup>
import { computed, nextTick, shallowRef, useTemplateRef, watch } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { screens } from '@/features'
import AppLayout from '@/features/shell/AppLayout.vue'
import AppNavigation from '@/features/shell/AppNavigation.vue'
import {
  AccountView, AdminScreen, SignInView, useAdminController, useAuthController,
} from '@/modules/auth'

const auth = useAuthController()
const {
  config, session, csrfToken, loading, busy: authBusy, view, pageError, pageNotice,
  authError, showSignIn, mustChangePassword,
} = auth

const admin = useAdminController({
  csrfToken,
  session,
  setView: (nextView) => { view.value = nextView },
  setPageNotice: (notice) => { pageNotice.value = notice },
  handleSessionError: auth.handleSessionError,
})
const busy = computed(() => authBusy.value || admin.busy.value)
const messages = useTemplateRef('messages')
watch(session, async (current) => {
  if (current) return
  admin.reset()
  await nextTick()
  messages.value?.scrollIntoView({ block: 'nearest' })
})

// One screen can open by itself. It's asked once for each session, after sign-in has
// finished setting the page up.
let askedSession = null
const answeredSession = shallowRef(null)
const waitingToOpen = computed(
  () => Boolean(session.value) && !mustChangePassword.value && answeredSession.value !== session.value,
)
watch(() => waitingToOpen.value && !loading.value && !authBusy.value, async (ready) => {
  const current = session.value
  if (!ready || askedSession === current) return
  askedSession = current
  const screen = screens.find((item) => item.claimFirstOpen)
  let opens = false
  let failure = null
  try {
    opens = await screen?.claimFirstOpen(csrfToken.value)
  } catch (error) {
    failure = error
  }
  // Someone may have signed out, or someone else signed in, before the answer came.
  if (session.value !== current) return
  answeredSession.value = current
  if (opens) view.value = screen.id
  // Only an expired session matters here. After any other failure, Account opens as usual.
  if (failure) auth.handleSessionError(failure)
})

const navigation = computed(() => [
  { id: 'account', label: 'Account' },
  ...screens,
  ...(session.value?.user.is_admin ? [{ id: 'admin', label: 'Administration' }] : []),
])
const featureScreen = computed(() => screens.find((screen) => screen.id === view.value))
const pageTitle = computed(() => (
  view.value === 'admin' ? 'Administration'
    : view.value === 'account' ? 'Your account'
      : featureScreen.value?.label ?? 'Your account'
))
const pageDescription = computed(() => ({
  account: 'Manage the ways you sign in to Wellspent.',
  'household-profile': 'The information this household has saved about itself.',
  pay: 'Pay details for a selected year.',
  spending: 'Household spending for a selected month.',
  admin: 'Manage account access and identity link requests.',
}[view.value] ?? ''))

async function selectView(id) {
  view.value = id
  if (id === 'admin') await admin.loadAdminData()
}
</script>

<template>
  <AppLayout :session="session" :loading="loading" :busy="busy" @sign-out="auth.signOut">
    <template #navigation>
      <AppNavigation
        v-if="session && navigation.length > 1 && !mustChangePassword && !waitingToOpen"
        :items="navigation"
        :current="view"
        @select="selectView"
      />
    </template>

    <div ref="messages" class="scroll-mb-4">
      <Alert v-if="pageError" variant="destructive" class="mt-6">
        <AlertDescription>{{ pageError }}</AlertDescription>
        <Button v-if="!config" variant="link" type="button" @click="auth.initialize">Try again</Button>
      </Alert>
      <Alert v-if="pageNotice" class="mt-6" role="status">
        <AlertDescription class="min-w-0 break-words">{{ pageNotice }}</AlertDescription>
      </Alert>
    </div>

    <section v-if="loading" class="flex min-h-96 flex-1 items-center justify-center text-muted-foreground" aria-live="polite">
      <p>Checking your sign-in…</p>
    </section>
    <section v-else-if="!config" class="flex min-h-96 flex-1 flex-col items-center justify-center gap-4 text-center" aria-labelledby="setup-title">
      <h1 id="setup-title" class="text-2xl font-semibold">Sign-in is unavailable</h1>
      <p class="text-muted-foreground">We couldn’t load the sign-in options. Check your connection, then try again.</p>
      <Button type="button" @click="auth.initialize">Try again</Button>
    </section>
    <SignInView
      v-else-if="showSignIn"
      :config="config"
      :busy="busy"
      :error="authError"
      :sign-in="auth.signIn"
      :autofocus="!pageError && !pageNotice"
      @oidc="auth.startOidcFlow"
    />
    <section v-else class="flex flex-1 flex-col gap-6 py-10 sm:py-12" aria-labelledby="page-title">
      <header v-if="!waitingToOpen" class="flex flex-col gap-2">
        <h1 id="page-title" class="text-4xl font-semibold tracking-tight text-foreground sm:text-5xl">{{ pageTitle }}</h1>
        <p v-if="pageDescription" class="max-w-prose text-muted-foreground">{{ pageDescription }}</p>
      </header>
      <p v-if="waitingToOpen" class="mt-8 text-muted-foreground" role="status">Loading…</p>
      <AccountView
        v-else-if="view === 'account'"
        :config="config"
        :busy="busy"
        :must-change-password="mustChangePassword"
        :change-password="auth.changePassword"
        @oidc="auth.startOidcFlow"
      />
      <AdminScreen
        v-else-if="view === 'admin'"
        :config="config"
        :session="session"
        :busy="busy"
        :admin="admin"
      />
      <component
        :is="featureScreen.component"
        v-else-if="featureScreen"
        :session="session"
        @session-error="auth.handleSessionError"
      />
    </section>
  </AppLayout>
</template>
