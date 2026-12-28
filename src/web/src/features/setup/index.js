import { getJson } from '@/modules/auth'
import SetupScreen from './SetupScreen.vue'

export const setupScreen = {
  id: 'setup',
  label: 'Setup',
  component: SetupScreen,
  opensItself: async () => (await getJson('api/setup')).step !== 'done',
}
