function endpointUrl(path) {
  const relativePath = path.replace(/^\/+/, '')
  return new URL(relativePath, document.baseURI)
}

export async function apiRequest(path, { method = 'GET', body, csrfToken = '' } = {}) {
  const headers = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (csrfToken) headers['X-CSRF-Token'] = csrfToken

  let response
  try {
    response = await fetch(endpointUrl(path), {
      method,
      headers,
      credentials: 'same-origin',
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new Error('Could not reach Wellspent. Check your connection and try again.')
  }

  if (!response.ok) {
    let responseBody = null
    try {
      responseBody = await response.json()
    } catch {
      responseBody = null
    }
    const serverMessage = safeServerMessage(
      responseBody?.detail ?? responseBody?.message ?? responseBody?.error,
      response.status,
    )
    const error = new Error(
      errorMessage({
        status: response.status,
        serverMessage,
        requiresRecentAuth: isRecentAuthenticationError(serverMessage),
      }),
    )
    error.status = response.status
    error.serverMessage = serverMessage
    error.requiresRecentAuth = isRecentAuthenticationError(serverMessage)
    throw error
  }

  if (response.status === 204) return null
  try {
    return await response.json()
  } catch {
    throw new Error('Wellspent returned an unreadable response. Please try again.')
  }
}

export function getJson(path) {
  return apiRequest(path)
}

export async function getCsrfToken() {
  const result = await getJson('api/auth/csrf')
  if (typeof result?.csrf_token !== 'string' || !result.csrf_token) {
    throw new Error('Could not start a secure sign-in. Refresh the page and try again.')
  }
  return result.csrf_token
}

export function errorMessage(error) {
  if (error.requiresRecentAuth) {
    return 'This action requires a recent sign-in (within 5 minutes). Sign out and sign in again, then retry.'
  }
  if (error.status === 401) return 'That username and password were not accepted.'
  if (error.serverMessage && error.status < 500) return error.serverMessage
  if (error.status === 403) {
    return 'This action is not allowed or its security check failed. Reload the page and try again.'
  }
  if (error.status === 404) return 'That item is no longer available. Refresh and try again.'
  if (error.status === 409) return 'This account or identity conflicts with an existing record.'
  if (error.status === 422 || error.status === 400) {
    return 'The request was not accepted. Check the information and password requirements.'
  }
  if (error.status === 429) return 'Too many attempts. Wait a little while, then try again.'
  if (error.status >= 500) return 'The service could not complete that request. Try again later.'
  return error.message || 'Something went wrong. Please try again.'
}

const CALLBACK_ERRORS = {
  invalid_response: 'That sign-in attempt expired or could not be confirmed. Try again.',
  provider_failed: 'The identity provider did not complete the sign-in. Try again.',
  not_authorized:
    'That identity is not connected to an active Wellspent account. You can request access below, or ask your administrator.',
  already_linked: 'That identity is already connected to an account.',
}

const CALLBACK_NOTICES = {
  link_requested:
    'Your request was sent. An administrator must approve it before you can sign in with that identity.',
}

// Reads the result of an identity provider round trip, then removes it from the address bar.
export function takeCallbackResult() {
  const url = new URL(window.location.href)
  const error = url.searchParams.get('auth_error')
  const notice = url.searchParams.get('auth_notice')
  if (error === null && notice === null) return { error: '', notice: '' }
  url.searchParams.delete('auth_error')
  url.searchParams.delete('auth_notice')
  window.history.replaceState(window.history.state, '', url)
  const unknownError = 'Sign-in could not be completed. Try again.'
  return {
    error:
      error === null
        ? ''
        : Object.hasOwn(CALLBACK_ERRORS, error)
          ? CALLBACK_ERRORS[error]
          : unknownError,
    notice: Object.hasOwn(CALLBACK_NOTICES, notice) ? CALLBACK_NOTICES[notice] : '',
  }
}

function safeServerMessage(value, status) {
  if (status >= 500 || typeof value !== 'string') return ''
  return value.replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 240)
}

function isRecentAuthenticationError(message) {
  return /sign in again before|recent.{0,32}auth|auth.{0,32}recent|reauthenticat|within\s+(?:five|5)\s+minutes|fresh\s+sign[\s-]?in/i.test(
    message,
  )
}
