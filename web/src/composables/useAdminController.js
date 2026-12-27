import { computed, reactive, shallowRef } from 'vue'
import { apiRequest, errorMessage, getJson } from '../authClient.js'

export function useAdminController({ csrfToken, session, setView, setPageNotice, handleSessionError }) {
  const users = shallowRef([])
  const linkRequests = shallowRef([])
  const busy = shallowRef(false)
  const adminError = shallowRef('')
  const adminNotice = shallowRef('')
  const resetUser = shallowRef(null)
  const emailUser = shallowRef(null)
  const resetPassword = shallowRef('')
  const emailForm = reactive({ email: '', verified: false })
  const linkUserIds = reactive({})

  const activeUsers = computed(() => users.value.filter((user) => user.active))

  function clearMessages() {
    adminError.value = ''
    adminNotice.value = ''
  }

  function reset() {
    users.value = []
    linkRequests.value = []
    resetUser.value = null
    emailUser.value = null
    resetPassword.value = ''
    emailForm.email = ''
    emailForm.verified = false
    for (const id of Object.keys(linkUserIds)) delete linkUserIds[id]
    clearMessages()
  }

  function handleError(error) {
    if (!handleSessionError(error)) adminError.value = errorMessage(error)
  }

  async function loadAdminData() {
    adminError.value = ''
    const requestSession = session.value
    try {
      const [userData, requestData] = await Promise.all([
        getJson('api/admin/users'),
        getJson('api/admin/link-requests'),
      ])
      if (session.value !== requestSession) return
      users.value = Array.isArray(userData) ? userData : []
      linkRequests.value = Array.isArray(requestData) ? requestData : []
      for (const request of linkRequests.value) {
        linkUserIds[request.id] ??= request.requester_id ?? ''
      }
    } catch (error) {
      if (session.value === requestSession) handleError(error)
    }
  }

  async function createUser(payload) {
    clearMessages()
    busy.value = true
    try {
      await apiRequest('api/admin/users', {
        method: 'POST',
        body: payload,
        csrfToken: csrfToken.value,
      })
      adminNotice.value = 'The user account was created.'
      await loadAdminData()
      return true
    } catch (error) {
      handleError(error)
      return false
    } finally {
      busy.value = false
    }
  }

  async function resetUserPassword(payload) {
    clearMessages()
    busy.value = true
    try {
      await apiRequest(`api/admin/users/${encodeURIComponent(payload.userId)}/reset`, {
        method: 'POST',
        body: { password: payload.password },
        csrfToken: csrfToken.value,
      })
      adminNotice.value = `A temporary password was set for ${payload.username}.`
      resetUser.value = null
      resetPassword.value = ''
      return true
    } catch (error) {
      handleError(error)
      return false
    } finally {
      busy.value = false
    }
  }

  async function saveUserEmail(payload) {
    clearMessages()
    busy.value = true
    const email = payload.email.trim() || null
    try {
      await apiRequest(`api/admin/users/${encodeURIComponent(payload.userId)}/email`, {
        method: 'POST',
        body: { email, verified: Boolean(email && payload.verified) },
        csrfToken: csrfToken.value,
      })
      emailUser.value = null
      emailForm.email = ''
      emailForm.verified = false
      if (payload.userId === session.value?.user.id) {
        session.value = null
        csrfToken.value = ''
        setView('account')
        setPageNotice(
          'Your matching email was updated. All your sessions were ended. Sign in again to continue.',
        )
        return true
      }
      adminNotice.value =
        `The matching email for ${payload.username} was updated. All their sessions were ended.`
      await loadAdminData()
      return true
    } catch (error) {
      handleError(error)
      return false
    } finally {
      busy.value = false
    }
  }

  async function disableUser(payload) {
    clearMessages()
    busy.value = true
    try {
      await apiRequest(`api/admin/users/${encodeURIComponent(payload.userId)}/disable`, {
        method: 'POST',
        csrfToken: csrfToken.value,
      })
      adminNotice.value = `${payload.username} can no longer sign in.`
      if (resetUser.value?.id === payload.userId) resetUser.value = null
      await loadAdminData()
      return true
    } catch (error) {
      handleError(error)
      return false
    } finally {
      busy.value = false
    }
  }

  async function unlinkIdentity(payload) {
    clearMessages()
    busy.value = true
    try {
      await apiRequest(`api/admin/users/${encodeURIComponent(payload.userId)}/identities/unlink`, {
        method: 'POST',
        body: { issuer: payload.identity.issuer, subject: payload.identity.subject },
        csrfToken: csrfToken.value,
      })
      if (payload.userId === session.value?.user.id) {
        session.value = null
        csrfToken.value = ''
        setView('account')
        setPageNotice(
          'The identity was removed and all your sessions were ended. Sign in again to continue.',
        )
        return true
      }
      adminNotice.value =
        `The identity was removed from ${payload.username}. Their sessions were ended and their matching email is no longer verified.`
      await loadAdminData()
      return true
    } catch (error) {
      handleError(error)
      return false
    } finally {
      busy.value = false
    }
  }

  async function approveLink(request) {
    const userId = linkUserIds[request.id]
    if (!userId) {
      adminError.value = 'Choose an account for this identity before approving it.'
      return false
    }
    clearMessages()
    busy.value = true
    try {
      await apiRequest(
        `api/admin/link-requests/${encodeURIComponent(request.id)}/approve`,
        {
          method: 'POST',
          body: { user_id: userId },
          csrfToken: csrfToken.value,
        },
      )
      adminNotice.value = 'The identity was linked to the selected account.'
      delete linkUserIds[request.id]
      await loadAdminData()
      return true
    } catch (error) {
      handleError(error)
      return false
    } finally {
      busy.value = false
    }
  }

  return {
    users,
    linkRequests,
    activeUsers,
    busy,
    adminError,
    adminNotice,
    resetUser,
    emailUser,
    resetPassword,
    emailForm,
    linkUserIds,
    clearMessages,
    reset,
    loadAdminData,
    createUser,
    resetUserPassword,
    saveUserEmail,
    disableUser,
    unlinkIdentity,
    approveLink,
  }
}
