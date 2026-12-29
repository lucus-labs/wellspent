import { computed, onMounted, shallowRef } from 'vue'
import {
  apiRequest,
  errorMessage,
  getCsrfToken,
  getJson,
  takeCallbackResult,
} from './authClient.js'

export function useAuthController() {
  const config = shallowRef(null)
  const session = shallowRef(null)
  const csrfToken = shallowRef('')
  const loading = shallowRef(true)
  const busy = shallowRef(false)
  const view = shallowRef('account')
  const pageError = shallowRef('')
  const pageNotice = shallowRef('')
  const authError = shallowRef('')

  const showSignIn = computed(() => !session.value)
  const mustChangePassword = computed(
    () => Boolean(session.value?.user?.must_change_password),
  )

  function clearMessages() {
    pageError.value = ''
    pageNotice.value = ''
    authError.value = ''
  }

  function handleSessionError(error) {
    if (!error.requiresRecentAuth && error.status === 401 && session.value) {
      session.value = null
      csrfToken.value = ''
      view.value = 'account'
      pageNotice.value = ''
      pageError.value = 'Your session has expired. Sign in again to continue.'
      return true
    }
    return false
  }

  function handleRequestError(error, authAction = false) {
    if (handleSessionError(error)) return
    const message = errorMessage(error)
    if (authAction) authError.value = message
    else pageError.value = message
  }

  async function refreshSession() {
    const current = await getJson('api/auth/session')
    if (!current.user) throw new Error('Your session could not be confirmed. Sign in again.')
    session.value = current
    csrfToken.value = current.csrf_token || ''
  }

  async function initialize() {
    loading.value = true
    clearMessages()
    const callback = takeCallbackResult()
    try {
      config.value = await getJson('api/auth/config')
      if (typeof config.value?.local !== 'boolean' || typeof config.value?.oidc !== 'boolean') {
        throw new Error('Authentication settings could not be loaded.')
      }
      try {
        const current = await getJson('api/auth/session')
        session.value = current.user ? current : null
        csrfToken.value = current.csrf_token || ''
      } catch (error) {
        if (error.status !== 401) throw error
        session.value = null
        csrfToken.value = ''
      }
      pageError.value = session.value ? callback.error : ''
      authError.value = session.value ? '' : callback.error
      pageNotice.value = callback.notice
      return Boolean(session.value)
    } catch (error) {
      pageError.value = errorMessage(error)
      return false
    } finally {
      loading.value = false
    }
  }

  async function signIn(payload) {
    authError.value = ''
    busy.value = true
    try {
      const loginCsrfToken = await getCsrfToken()
      await apiRequest('api/auth/login', {
        method: 'POST',
        body: payload,
        csrfToken: loginCsrfToken,
      })
      await refreshSession()
      pageError.value = ''
      pageNotice.value = `Signed in as ${session.value.user.username}.`
      view.value = 'account'
      return true
    } catch (error) {
      handleRequestError(error, true)
      return false
    } finally {
      busy.value = false
    }
  }

  async function startOidcFlow(endpoint) {
    authError.value = ''
    pageError.value = ''
    busy.value = true
    try {
      const token = session.value ? csrfToken.value : await getCsrfToken()
      const result = await apiRequest(endpoint, { method: 'POST', csrfToken: token })
      if (typeof result?.url !== 'string' || !result.url.trim()) {
        throw new Error('The identity provider returned an invalid sign-in address.')
      }
      const destination = new URL(result.url, document.baseURI)
      if (destination.protocol !== 'https:') {
        throw new Error('The identity provider returned an insecure sign-in address.')
      }
      window.location.assign(destination.href)
    } catch (error) {
      if (error instanceof TypeError) {
        authError.value = 'The identity provider returned an invalid sign-in address.'
      } else {
        handleRequestError(error, !session.value)
      }
    } finally {
      busy.value = false
    }
  }

  async function signOut() {
    const current = session.value
    clearMessages()
    busy.value = true
    try {
      await apiRequest('api/auth/logout', { method: 'POST', csrfToken: csrfToken.value })
      session.value = null
      csrfToken.value = ''
      view.value = 'account'
      clearMessages()
      pageNotice.value = 'You are signed out.'
    } catch (error) {
      // If another request already ended this session, the page already says why.
      if (session.value === current) handleRequestError(error)
    } finally {
      busy.value = false
    }
  }

  async function changePassword(payload) {
    pageError.value = ''
    pageNotice.value = ''
    if (payload.new_password !== payload.confirm_password) {
      pageError.value = 'The new passwords do not match.'
      return false
    }
    busy.value = true
    try {
      await apiRequest('api/auth/password', {
        method: 'POST',
        body: {
          current_password: payload.current_password,
          new_password: payload.new_password,
        },
        csrfToken: csrfToken.value,
      })
      session.value = null
      csrfToken.value = ''
      view.value = 'account'
      pageNotice.value =
        'Your password was changed. All active sessions, including this one, have been signed out. Sign in again to continue.'
      return true
    } catch (error) {
      handleRequestError(error)
      return false
    } finally {
      busy.value = false
    }
  }

  onMounted(initialize)

  return {
    config,
    session,
    csrfToken,
    loading,
    busy,
    view,
    pageError,
    pageNotice,
    authError,
    showSignIn,
    mustChangePassword,
    initialize,
    signIn,
    signOut,
    startOidcFlow,
    changePassword,
    handleSessionError,
  }
}
