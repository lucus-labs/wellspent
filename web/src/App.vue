<script setup>
import { watch } from 'vue'
import SignInView from './components/SignInView.vue'
import AccountView from './components/AccountView.vue'
import AdminView from './components/AdminView.vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { useAuthController } from './composables/useAuthController.js'
import { useAdminController } from './composables/useAdminController.js'

const auth = useAuthController()
const {
  config, session, csrfToken, loading, busy, view, pageError, pageNotice,
  authError, showSignIn, mustChangePassword,
} = auth

const admin = useAdminController({
  csrfToken,
  session,
  setView: (nextView) => { view.value = nextView },
  setPageNotice: (notice) => { pageNotice.value = notice },
  handleSessionError: auth.handleSessionError,
})
const {
  users, linkRequests, activeUsers, busy: adminBusy, adminError, adminNotice,
  resetUser, emailUser, linkUserIds,
} = admin
watch(session, (current) => {
  if (!current) admin.reset()
})

async function handleSignIn(payload) {
  return auth.signIn(payload)
}

async function openAdmin() {
  view.value = 'admin'
  await admin.loadAdminData()
}

function openReset(user) {
  resetUser.value = user
}

function editUserEmail(user) {
  emailUser.value = user
  admin.clearMessages()
}
</script>

<template>
  <main class="mx-auto flex min-h-screen w-[calc(100%-2rem)] max-w-6xl flex-col sm:w-[calc(100%-4rem)]" :aria-busy="loading || busy || adminBusy">
    <header class="flex h-20 items-center justify-between border-b">
      <a class="text-xl font-bold tracking-tighter text-foreground no-underline" href="./" aria-label="Wellspent home">wellspent<span class="text-primary">.</span></a>
      <div v-if="session" class="flex items-center gap-3">
        <span class="max-w-32 truncate text-sm text-muted-foreground">{{ session.user.username }}</span>
        <Button variant="ghost" type="button" :disabled="busy || adminBusy" @click="auth.signOut">Sign out</Button>
      </div>
      <span v-else class="text-sm text-muted-foreground">Canadian retirement planning</span>
    </header>

    <Alert v-if="pageError" variant="destructive" class="mt-4">
      <AlertDescription>{{ pageError }}</AlertDescription>
      <Button v-if="!config" variant="link" type="button" @click="auth.initialize">Try again</Button>
    </Alert>
    <Alert v-if="pageNotice" class="mt-4" role="status">
      <AlertDescription>{{ pageNotice }}</AlertDescription>
    </Alert>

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
      :sign-in="handleSignIn"
      @oidc="auth.startOidcFlow"
    />
    <section v-else class="flex-1 py-10 sm:py-14" aria-labelledby="account-title">
      <div class="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p class="text-xs font-bold tracking-widest text-muted-foreground uppercase">Your account</p>
          <h1 id="account-title" class="mt-3 text-3xl font-semibold tracking-tight sm:text-5xl">Hello, {{ session.user.username }}<span class="text-primary">.</span></h1>
        </div>
        <nav v-if="session.user.is_admin && !mustChangePassword" class="flex gap-2" aria-label="Account sections">
          <Button :variant="view === 'account' ? 'secondary' : 'ghost'" type="button" :aria-current="view === 'account' ? 'page' : undefined" @click="view = 'account'">Account</Button>
          <Button :variant="view === 'admin' ? 'secondary' : 'ghost'" type="button" :aria-current="view === 'admin' ? 'page' : undefined" @click="openAdmin">Administration</Button>
        </nav>
      </div>
      <AccountView
        v-if="view === 'account'"
        :config="config"
        :busy="busy || adminBusy"
        :must-change-password="mustChangePassword"
        :change-password="auth.changePassword"
        @oidc="auth.startOidcFlow"
      />
      <AdminView
        v-else
        :config="config"
        :session="session"
        :users="users"
        :active-users="activeUsers"
        :link-requests="linkRequests"
        :busy="busy || adminBusy"
        :error="adminError"
        :notice="adminNotice"
        :reset-user="resetUser"
        :email-user="emailUser"
        :link-user-ids="linkUserIds"
        :create-user="admin.createUser"
        :reset-password="admin.resetUserPassword"
        @refresh="admin.loadAdminData"
        @open-reset="openReset"
        @edit-email="editUserEmail"
        @save-email="admin.saveUserEmail"
        @disable-user="admin.disableUser"
        @unlink-identity="admin.unlinkIdentity"
        @approve-link="admin.approveLink"
        @select-link="(id, userId) => { linkUserIds[id] = userId }"
        @cancel-reset="resetUser = null"
        @cancel-email="emailUser = null"
      />
    </section>
    <footer class="flex justify-between border-t py-6 text-xs text-muted-foreground">
      <span class="font-bold text-foreground">wellspent</span>
      <span>Plan for what matters.</span>
    </footer>
  </main>
</template>
