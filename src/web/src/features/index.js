import { householdProfileScreen } from './household_profile'

// Screens shown to signed-in users, in navigation order.
//
// Each feature lives in its own folder here and adds one entry:
//   { id: 'budget', label: 'Budget', component: BudgetScreen }
//
// The ids 'account' and 'admin' are taken. A screen receives the current
// `session` as a prop, including the `csrf_token` that changes must send, and
// emits `session-error` with any failed request's error so an expired session
// returns to sign-in. Import request helpers from '@/modules/auth'.
export const screens = [householdProfileScreen]
