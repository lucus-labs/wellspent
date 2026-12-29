import HouseholdProfileScreen from './HouseholdProfileScreen.vue'
import { claimFirstOpen } from './profile.js'

export const householdProfileScreen = {
  id: 'household-profile',
  label: 'Household profile',
  component: HouseholdProfileScreen,
  claimFirstOpen,
}
