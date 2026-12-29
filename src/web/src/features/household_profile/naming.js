// Decides what the page calls each adult. An adult is 'first' or 'second', as in the saved
// profile, but people see a saved name, or "owner" and "other adult".
const TITLES = { first: 'Owner', second: 'Other adult' }

// Error messages use these, because an error never repeats a name.
export const ROLES = { first: 'the owner', second: 'the other adult', adding: "the adult you're adding" }

function startSentence(text) {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

// Takes out the characters that change the order of the text around them.
export function withoutControls(text) {
  return text.replace(/[\u202a-\u202e\u2066-\u2069]/g, '')
}

// Marks a name in a sentence, so NamedText can keep it apart from the words around it. The
// name itself never has these marks, because withoutControls takes them out.
const mark = (name) => `\u2068${name}\u2069`

const nameOf = (adult, profile) => (
  withoutControls((adult === 'first' ? profile : profile.second_adult)?.name ?? '')
)

// Two names match if they differ only in capitals, spaces, characters nobody can see, or how
// the same letter is typed.
function lookOf(name) {
  return name.normalize('NFKC').replace(/\p{Default_Ignorable_Code_Point}/gu, '').replace(/[\s\u2800]+/gu, ' ').trim().toLowerCase()
}

// A name that nobody can see counts as no name, just like one that isn't saved.
export function isBlank(name) {
  return !lookOf(name ?? '')
}

// Says what to call one adult in a profile. "label" goes inside a sentence, and "start" begins
// one. "withRole" always says the role too. A sentence with any of these is for NamedText, and
// withoutControls makes it plain text for an aria-label.
export function describeAdult(adult, profile) {
  const name = nameOf(adult, profile)
  const same = lookOf(name) === lookOf(nameOf(adult === 'first' ? 'second' : 'first', profile))
  const title = TITLES[adult]
  const role = ROLES[adult]
  if (isBlank(name)) return { name: '', title, label: role, start: startSentence(role), withRole: role }
  const label = same ? `${mark(name)} (${title.toLowerCase()})` : mark(name)
  return { name, title: same || adult === 'first' ? title : '', label, start: label, withRole: `${role}, ${mark(name)}` }
}

// Begins a sentence about the second adult being removed.
export function startRemoved(profile) {
  const { name, withRole } = describeAdult('second', profile)
  return startSentence(name ? `${withRole},` : withRole)
}

// A sentence for each adult with something missing. Nobody added is never something missing.
export function missingDetails(profile) {
  return ['first', ...(profile.second_adult ? ['second'] : [])].flatMap((adult) => {
    const { name, birth_date: birthDate } = adult === 'first' ? profile : profile.second_adult
    const missing = [...(isBlank(name) ? ['a name'] : []), ...(birthDate === null ? ['a birth date'] : [])]
    return missing.length ? [`${describeAdult(adult, profile).start} is missing ${missing.join(' and ')}.`] : []
  })
}
