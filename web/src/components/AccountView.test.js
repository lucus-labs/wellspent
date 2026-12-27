import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AccountView from './AccountView.vue'

it('retains the password draft when a change is rejected', async () => {
  const changePassword = vi.fn().mockResolvedValue(false)
  const wrapper = mount(AccountView, {
    props: { config: { local: true, oidc: false }, changePassword },
  })
  await wrapper.find('[name="current_password"]').setValue('old-password')
  await wrapper.find('[name="new_password"]').setValue('new-long-password')
  await wrapper.find('[name="confirm_password"]').setValue('different-password')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(changePassword).toHaveBeenCalledWith({
    current_password: 'old-password',
    new_password: 'new-long-password',
    confirm_password: 'different-password',
  })
  expect(wrapper.find('[name="new_password"]').element.value).toBe('new-long-password')
})
