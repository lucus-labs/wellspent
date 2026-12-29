// Decides what the page calls each adult. An adult is 'first' or 'second', as in the saved
// profile, but people see a saved name, or "owner" and "other adult".
const TITLES = { first: 'Owner', second: 'Other adult' }

// Error messages use these, because an error never repeats a name.
export const ROLES = { first: 'the owner', second: 'the other adult', adding: "the adult you're adding" }

export function startSentence(text) {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

const nameOf = (adult, profile) => (adult === 'first' ? profile : profile.second_adult)?.name ?? ''

// Two names that look the same on the page have to match here, even if they're typed differently.
function lookOf(name) {
  return name.normalize('NFKC').replace(/\p{Default_Ignorable_Code_Point}/gu, '').replace(/\s+/gu, ' ').trim().toLowerCase()
}

// A name that nobody can see counts as no name, just like one that isn't saved.
export function isBlank(name) {
  return !lookOf(name ?? '')
}

// Says what to call one adult in a profile. "label" goes inside a sentence, and "start" begins one.
export function describeAdult(adult, profile) {
  const name = nameOf(adult, profile)
  const same = lookOf(name) === lookOf(nameOf(adult === 'first' ? 'second' : 'first', profile))
  const title = TITLES[adult]
  if (isBlank(name)) return { name: '', title, label: ROLES[adult], start: startSentence(ROLES[adult]) }
  const label = same ? `${name} (${title.toLowerCase()})` : name
  return { name, title: same || adult === 'first' ? title : '', label, start: label }
}

// A sentence for each adult with something missing. Nobody added is never something missing.
export function missingDetails(profile) {
  return ['first', ...(profile.second_adult ? ['second'] : [])].flatMap((adult) => {
    const { name, birth_date: birthDate } = adult === 'first' ? profile : profile.second_adult
    const missing = [...(isBlank(name) ? ['a name'] : []), ...(birthDate === null ? ['a birth date'] : [])]
    return missing.length ? [`${describeAdult(adult, profile).start} is missing ${missing.join(' and ')}.`] : []
  })
}
