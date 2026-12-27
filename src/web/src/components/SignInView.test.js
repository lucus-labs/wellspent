import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import SignInView from './SignInView.vue'

describe('SignInView', () => {
  it('submits trimmed credentials and retains the password on failure', async () => {
    const signIn = vi.fn().mockResolvedValue(false)
    const wrapper = mount(SignInView, {
      props: { config: { local: true, oidc: true }, signIn },
    })
    expect(wrapper.text()).toContain('Continue with identity provider')
    await wrapper.find('input[name="username"]').setValue(' lucus ')
    await wrapper.find('input[name="password"]').setValue('long-enough-password')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(signIn).toHaveBeenCalledWith({ username: 'lucus', password: 'long-enough-password' })
    expect(wrapper.find('input[name="password"]').element.value).toBe('long-enough-password')
  })
})
