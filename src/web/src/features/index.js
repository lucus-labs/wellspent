import { householdProfileScreen } from './household_profile'
import { payScreen } from './pay'
import { spendingScreen } from './spending'

// Screens shown to signed-in users, in navigation order.
//
// Each feature lives in its own folder here and adds one entry:
//   { id: 'budget', label: 'Budget', component: BudgetScreen }
//
// The ids 'account' and 'admin' are taken. A screen receives the current
// `session` as a prop, including the `csrf_token` that changes must send, and
// emits `session-error` with any failed request's error so an expired session
// returns to sign-in. Import request helpers from '@/modules/auth'.
//
// One entry can also have `claimFirstOpen(csrfToken)`, to open its screen by itself. The
// app calls it once for each session, after any required password change, and opens the
// screen if it returns true. If it fails, Account opens. The API must record the claim
// before it answers, so that only one tab or device is told to open the screen.
export const screens = [householdProfileScreen, payScreen, spendingScreen]
