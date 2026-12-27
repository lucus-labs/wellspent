<script setup>
import AdminView from './AdminView.vue'

const props = defineProps({
  config: { type: Object, required: true },
  session: { type: Object, required: true },
  busy: Boolean,
  admin: { type: Object, required: true },
})
const {
  users, linkRequests, activeUsers, adminError, adminNotice,
  resetUser, emailUser, linkUserIds,
} = props.admin

function openReset(user) {
  resetUser.value = user
}

function editUserEmail(user) {
  emailUser.value = user
  props.admin.clearMessages()
}
</script>

<template>
  <AdminView
    :config="config"
    :session="session"
    :users="users"
    :active-users="activeUsers"
    :link-requests="linkRequests"
    :busy="busy"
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
</template>
