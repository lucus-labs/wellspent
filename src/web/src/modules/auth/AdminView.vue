<script setup>
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Empty, EmptyDescription } from '@/components/ui/empty'
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldSet } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

const props = defineProps({
  config: { type: Object, required: true },
  session: { type: Object, required: true },
  users: { type: Array, default: () => [] },
  activeUsers: { type: Array, default: () => [] },
  linkRequests: { type: Array, default: () => [] },
  busy: Boolean,
  error: { type: String, default: '' },
  notice: { type: String, default: '' },
  resetUser: { type: Object, default: null },
  emailUser: { type: Object, default: null },
  linkUserIds: { type: Object, required: true },
  createUser: { type: Function, required: true },
  resetPassword: { type: Function, required: true },
})
const emit = defineEmits([
  'refresh', 'openReset', 'editEmail', 'saveEmail', 'disableUser',
  'unlinkIdentity', 'approveLink', 'cancelReset', 'cancelEmail', 'selectLink',
])
const createUserForm = reactive({ username: '', email: '', password: '', is_admin: false })
const emailForm = reactive({ email: '', verified: false })
const resetPasswordDraft = ref('')
const tableArea = ref(null)
const scrollsSideways = ref(false)
let resizeObserver = null

function tableScroller() {
  return tableArea.value?.querySelector('[data-slot="table-container"]') || null
}

function measureTable() {
  const scroller = tableScroller()
  scrollsSideways.value = !!scroller && scroller.scrollWidth > scroller.clientWidth + 1
}

function revealFocused(event) {
  const scroller = tableScroller()
  if (!scroller || !scroller.contains(event.target)) return
  const box = scroller.getBoundingClientRect()
  const target = event.target.getBoundingClientRect()
  if (target.right > box.right) scroller.scrollLeft += target.right - box.right + 8
  else if (target.left < box.left) scroller.scrollLeft -= box.left - target.left + 8
}

watch(tableArea, (area) => {
  resizeObserver?.disconnect()
  measureTable()
  if (!area || typeof ResizeObserver === 'undefined') return
  resizeObserver ??= new ResizeObserver(measureTable)
  resizeObserver.observe(area)
  const table = area.querySelector('table')
  if (table) resizeObserver.observe(table)
}, { flush: 'post' })
onBeforeUnmount(() => resizeObserver?.disconnect())
watch(() => props.users, () => requestAnimationFrame(measureTable), { flush: 'post' })

watch(() => props.resetUser, () => { resetPasswordDraft.value = '' })
watch(() => props.emailUser, (user) => {
  emailForm.email = user?.email || ''
  emailForm.verified = false
})

async function submitCreate() {
  const payload = {
    username: createUserForm.username.trim(),
    email: createUserForm.email.trim(),
    is_admin: createUserForm.is_admin,
  }
  if (props.config.local) payload.password = createUserForm.password
  if (await props.createUser(payload)) {
    Object.assign(createUserForm, { username: '', email: '', password: '', is_admin: false })
  }
}

async function submitReset() {
  if (await props.resetPassword({
    userId: props.resetUser.id,
    username: props.resetUser.username,
    password: resetPasswordDraft.value,
  })) resetPasswordDraft.value = ''
}
</script>

<template>
  <section class="mt-10 flex flex-col gap-6" aria-labelledby="admin-title">
    <div class="flex items-end justify-between gap-4">
      <div>
        <p class="text-xs font-bold tracking-widest text-muted-foreground uppercase">Account access</p>
        <h2 id="admin-title" class="mt-2 text-2xl font-semibold">Administration</h2>
      </div>
      <Button variant="outline" type="button" :disabled="busy" @click="emit('refresh')">Refresh</Button>
    </div>
    <Alert v-if="error" variant="destructive"><AlertDescription>{{ error }}</AlertDescription></Alert>
    <Alert v-if="notice" role="status"><AlertDescription>{{ notice }}</AlertDescription></Alert>
    <Card>
      <CardHeader>
        <CardTitle><h3 id="create-user-title">Create an account</h3></CardTitle>
        <CardDescription>Accounts are created by an administrator. The email is used for trusted identity matching.</CardDescription>
      </CardHeader>
      <CardContent>
        <form aria-labelledby="create-user-title" @submit.prevent="submitCreate">
          <FieldGroup class="md:grid md:grid-cols-2">
            <Field>
              <FieldLabel for="create-username">Username</FieldLabel>
              <Input id="create-username" v-model="createUserForm.username" autocomplete="off" required />
            </Field>
            <Field>
              <FieldLabel for="create-email">Verified email address</FieldLabel>
              <Input id="create-email" v-model="createUserForm.email" type="email" autocomplete="email" :required="!config.local" />
              <FieldDescription>{{ config.local ? 'Optional. ' : 'Required for identity-provider sign-in. ' }}If provided, you are verifying ownership of this address for trusted identity matching.</FieldDescription>
            </Field>
            <Field v-if="config.local">
              <FieldLabel for="create-password">Initial password</FieldLabel>
              <Input id="create-password" v-model="createUserForm.password" type="password" autocomplete="new-password" minlength="15" maxlength="128" required />
              <FieldDescription>Use at least 15 characters.</FieldDescription>
            </Field>
            <FieldSet>
              <Field orientation="horizontal">
                <Checkbox id="create-admin" v-model="createUserForm.is_admin" />
                <FieldLabel for="create-admin">Administrator access</FieldLabel>
              </Field>
            </FieldSet>
            <Button class="w-fit" type="submit" :disabled="busy">{{ busy ? 'Creating…' : 'Create account' }}</Button>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
    <section class="flex flex-col gap-4" aria-labelledby="users-title">
      <div>
        <h3 id="users-title" class="text-lg font-semibold">User accounts</h3>
        <p class="text-sm text-muted-foreground">{{ users.length }} {{ users.length === 1 ? 'account' : 'accounts' }}</p>
      </div>
      <div v-if="users.length" ref="tableArea" data-testid="accounts-table-area" @focusin="revealFocused">
        <p v-if="scrollsSideways" data-testid="accounts-scroll-hint" class="mb-1 text-xs text-muted-foreground">This table is wider than the space it has. Scroll sideways to see every action. <span aria-hidden="true">→</span></p>
        <Table class="bg-card">
          <TableHeader><TableRow><TableHead>Account</TableHead><TableHead>Access</TableHead><TableHead>Status</TableHead><TableHead><span class="sr-only">Actions</span></TableHead></TableRow></TableHeader>
          <TableBody>
            <TableRow v-for="user in users" :key="user.id">
              <TableCell>
                <span class="block font-medium">{{ user.username }}</span>
                <span class="block text-xs text-muted-foreground">{{ user.email }}</span>
                <span v-for="identity in user.identities" :key="`${identity.issuer} ${identity.subject}`" class="block break-all text-xs text-muted-foreground">
                  Linked: {{ identity.subject }} ({{ identity.issuer }})
                  <Button variant="link" size="sm" type="button" :disabled="busy" :aria-label="`Unlink identity ${identity.subject} from ${user.username}`" @click="emit('unlinkIdentity', { userId: user.id, username: user.username, identity })">Unlink</Button>
                </span>
              </TableCell>
              <TableCell>{{ user.is_admin ? 'Administrator' : 'Member' }}</TableCell>
              <TableCell><Badge :variant="user.active ? 'default' : 'secondary'">{{ user.active ? 'Active' : 'Disabled' }}</Badge></TableCell>
              <TableCell>
                <div class="flex flex-wrap justify-end gap-1">
                  <Button variant="link" size="sm" type="button" :disabled="busy" @click="emit('editEmail', user)">Edit matching email</Button>
                  <Button v-if="user.active && config.local" variant="link" size="sm" type="button" :disabled="busy" @click="emit('openReset', user)">Reset password</Button>
                  <Button v-if="user.active" variant="destructive" size="sm" type="button" :disabled="busy || user.id === session.user.id" @click="emit('disableUser', { userId: user.id, username: user.username })">Disable</Button>
                  <span v-if="user.id === session.user.id" class="self-center text-xs text-muted-foreground">You</span>
                </div>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
      <Empty v-else class="border"><EmptyDescription>No accounts are available.</EmptyDescription></Empty>
      <Card v-if="resetUser && config.local">
        <CardHeader>
          <CardTitle><h4 id="reset-title">Set a temporary password</h4></CardTitle>
          <CardDescription>For {{ resetUser.username }}. This ends their current sessions and requires a password change at next sign-in.</CardDescription>
        </CardHeader>
        <CardContent>
          <form aria-labelledby="reset-title" @submit.prevent="submitReset">
            <FieldGroup>
              <Field><FieldLabel for="reset-password">Temporary password</FieldLabel><Input id="reset-password" v-model="resetPasswordDraft" type="password" autocomplete="new-password" minlength="15" maxlength="128" required /></Field>
              <div class="flex gap-2"><Button type="submit" :disabled="busy">{{ busy ? 'Saving…' : 'Set password' }}</Button><Button variant="ghost" type="button" :disabled="busy" @click="emit('cancelReset')">Cancel</Button></div>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
      <Card v-if="emailUser">
        <CardHeader>
          <CardTitle><h4 id="email-title">Matching email for {{ emailUser.username }}</h4></CardTitle>
          <CardDescription id="email-help">Automatic identity matching trusts this administrator-verified email. Confirm ownership independently before marking it verified. Leave the address blank to clear it, or leave verification unchecked to prevent automatic matching. Saving ends all sessions for this account, including yours if you are editing yourself. A recent administrator sign-in (within 5 minutes) is required.</CardDescription>
        </CardHeader>
        <CardContent>
          <form aria-labelledby="email-title" @submit.prevent="emit('saveEmail', { userId: emailUser.id, username: emailUser.username, email: emailForm.email, verified: emailForm.verified })">
            <FieldGroup>
              <Field><FieldLabel for="matching-email">Matching email address</FieldLabel><Input id="matching-email" v-model="emailForm.email" type="email" autocomplete="off" aria-describedby="email-help" /></Field>
              <FieldSet>
                <Field orientation="horizontal">
                  <Checkbox id="email-verified" v-model="emailForm.verified" :disabled="!emailForm.email.trim()" />
                  <FieldLabel for="email-verified">I have independently verified ownership of this email address.</FieldLabel>
                </Field>
              </FieldSet>
              <div class="flex gap-2"><Button type="submit" :disabled="busy">{{ busy ? 'Saving…' : 'Save matching email' }}</Button><Button variant="ghost" type="button" :disabled="busy" @click="emit('cancelEmail')">Cancel</Button></div>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
    </section>
    <section v-if="config.oidc" class="flex flex-col gap-4" aria-labelledby="link-requests-title">
      <div>
        <h3 id="link-requests-title" class="text-lg font-semibold">Identity link requests</h3>
        <p class="text-sm text-muted-foreground">Confirm the subject with the person before approving. The name and email come from the identity provider and are not verified.</p>
      </div>
      <div v-if="linkRequests.length" class="flex flex-col gap-3">
        <Card v-for="request in linkRequests" :key="request.id">
          <CardHeader>
            <CardTitle>Identity awaiting approval</CardTitle>
            <CardDescription>
              <span class="block break-all">Issuer: {{ request.issuer }}</span>
              <span class="block break-all">Subject: {{ request.subject }}</span>
              <span class="block">Requested by: {{ request.requester ? `${request.requester} (signed in)` : 'someone without an account session' }}</span>
              <span v-if="request.claimed_name" class="block">Unverified name: {{ request.claimed_name }}</span>
              <span v-if="request.claimed_email" class="block">Unverified email: {{ request.claimed_email }}</span>
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form @submit.prevent="emit('approveLink', request)">
              <FieldGroup class="sm:flex-row sm:items-end">
                <Field>
                  <FieldLabel :for="`link-${request.id}`">Link to account</FieldLabel>
                  <NativeSelect :id="`link-${request.id}`" :model-value="linkUserIds[request.id]" class="w-full" required @update:model-value="emit('selectLink', request.id, $event)">
                    <NativeSelectOption disabled value="">Choose an active account</NativeSelectOption>
                    <NativeSelectOption v-for="user in activeUsers" :key="user.id" :value="user.id">{{ user.username }}{{ user.email ? ` — ${user.email}` : '' }}</NativeSelectOption>
                  </NativeSelect>
                </Field>
                <Button type="submit" :disabled="busy">Approve link</Button>
              </FieldGroup>
            </form>
          </CardContent>
        </Card>
      </div>
      <Empty v-else class="border"><EmptyDescription>There are no identity link requests to review.</EmptyDescription></Empty>
    </section>
  </section>
</template>
