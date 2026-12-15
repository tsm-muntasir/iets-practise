import { describe, expect, it } from 'vitest'

import { hasErrors, validateChangePassword, validateContact, validateConsent, validateEmail, validateLogin, validateNewPassword, validateRegister, validateReset } from './validation'

const valid = {
  fullName: 'Ada Lovelace',
  email: 'ada@example.com',
  password: 'correct horse battery staple',
  confirmPassword: 'correct horse battery staple',
  acceptTerms: true,
  confirmAge: true,
}

describe('validateEmail', () => {
  it('accepts normal addresses and trims whitespace', () => {
    expect(validateEmail('ada@example.com')).toBeUndefined()
    expect(validateEmail('  ada@example.co.uk  ')).toBeUndefined()
  })

  it('rejects empty and malformed addresses', () => {
    for (const bad of ['', '   ', 'ada', 'ada@', '@example.com', 'ada@example', 'a b@example.com', 'ada@@example.com']) {
      expect(validateEmail(bad)).toBeDefined()
    }
  })

  it('rejects absurdly long addresses', () => {
    expect(validateEmail(`${'a'.repeat(250)}@example.com`)).toBeDefined()
  })
})

describe('validateNewPassword', () => {
  it('accepts a long passphrase with spaces and no digits or symbols', () => {
    expect(validateNewPassword('correct horse battery staple')).toBeUndefined()
  })

  it('enforces the length bounds', () => {
    expect(validateNewPassword('short-one')).toContain('at least 10')
    expect(validateNewPassword('x1'.repeat(65))).toContain('at most 128')
    expect(validateNewPassword('abcdefghij')).toBeUndefined()
  })

  it('rejects repetitive passwords', () => {
    expect(validateNewPassword('aaaaaaaaaaaa')).toBeDefined()
    expect(validateNewPassword('abababababab')).toBeDefined()
  })

  it('rejects passwords containing the email name or full name', () => {
    expect(validateNewPassword('xx-jonathan-xx-99', { email: 'jonathan@example.com' })).toContain('email')
    expect(validateNewPassword('my-name-is-rahman-1', { fullName: 'Abdur Rahman' })).toContain('name')
  })

  it('does not over-match short name parts', () => {
    expect(validateNewPassword('a-perfectly-fine-passphrase', { email: 'ab@example.com', fullName: 'Al Bo' })).toBeUndefined()
  })
})

describe('validateRegister', () => {
  it('accepts a complete form', () => {
    expect(hasErrors(validateRegister(valid))).toBe(false)
  })

  it('reports every missing field at once', () => {
    const errors = validateRegister({
      fullName: ' ',
      email: '',
      password: '',
      confirmPassword: '',
      acceptTerms: false,
      confirmAge: false,
    })
    expect(Object.keys(errors).sort()).toEqual(['acceptTerms', 'confirmAge', 'email', 'fullName', 'password'])
  })

  it('requires both consent boxes, including the age confirmation', () => {
    expect(validateRegister({ ...valid, confirmAge: false }).confirmAge).toContain('16')
    expect(validateRegister({ ...valid, acceptTerms: false }).acceptTerms).toBeDefined()
  })

  it('checks that the confirmation matches only when the password itself is fine', () => {
    expect(validateRegister({ ...valid, confirmPassword: 'different passphrase' }).confirmPassword).toContain('match')
    expect(validateRegister({ ...valid, password: 'short', confirmPassword: 'other' }).confirmPassword).toBeUndefined()
  })
})

describe('validateLogin', () => {
  it('needs an email and a password but sets no password policy', () => {
    expect(hasErrors(validateLogin({ email: 'ada@example.com', password: 'x' }))).toBe(false)
    expect(Object.keys(validateLogin({ email: 'nope', password: '' })).sort()).toEqual(['email', 'password'])
  })
})

describe('validateReset', () => {
  it('applies the password policy and the match check', () => {
    expect(hasErrors(validateReset({ password: 'a brand new passphrase', confirmPassword: 'a brand new passphrase' }))).toBe(false)
    expect(validateReset({ password: 'short', confirmPassword: 'short' }).password).toBeDefined()
    expect(validateReset({ password: 'a brand new passphrase', confirmPassword: 'nope' }).confirmPassword).toBeDefined()
  })
})

describe('validateConsent', () => {
  it('requires both boxes', () => {
    expect(hasErrors(validateConsent({ acceptTerms: true, confirmAge: true }))).toBe(false)
    expect(Object.keys(validateConsent({ acceptTerms: false, confirmAge: true }))).toEqual(['acceptTerms'])
    expect(Object.keys(validateConsent({ acceptTerms: true, confirmAge: false }))).toEqual(['confirmAge'])
    expect(Object.keys(validateConsent({ acceptTerms: false, confirmAge: false })).length).toBe(2)
  })
})

describe('validateChangePassword', () => {
  const base = { currentPassword: 'old passphrase here', newPassword: 'a brand new passphrase', confirmPassword: 'a brand new passphrase' }
  it('accepts a valid change', () => {
    expect(hasErrors(validateChangePassword(base))).toBe(false)
  })
  it('needs the current password, a policy-compliant new one, and a matching confirmation', () => {
    expect(validateChangePassword({ ...base, currentPassword: '' }).currentPassword).toBeDefined()
    expect(validateChangePassword({ ...base, newPassword: 'short', confirmPassword: 'short' }).newPassword).toBeDefined()
    expect(validateChangePassword({ ...base, confirmPassword: 'different one entirely' }).confirmPassword).toBeDefined()
  })
  it('rejects reusing the current password', () => {
    const same = { currentPassword: 'a brand new passphrase', newPassword: 'a brand new passphrase', confirmPassword: 'a brand new passphrase' }
    expect(validateChangePassword(same).newPassword).toContain('not using')
  })
  it('keeps the name and email rules', () => {
    expect(validateChangePassword({ ...base, newPassword: 'xx-lovelace-xx-99', confirmPassword: 'xx-lovelace-xx-99' }, { fullName: 'Ada Lovelace' }).newPassword).toContain('name')
  })
})

describe('validateContact', () => {
  const ok = { name: 'Ada', email: 'ada@example.com', message: 'I have a question about pricing.' }
  it('accepts a normal message', () => {
    expect(hasErrors(validateContact(ok))).toBe(false)
  })
  it('enforces the same limits as the server (10 to 2000 characters)', () => {
    expect(validateContact({ ...ok, message: 'too short' }).message).toBeDefined()
    expect(validateContact({ ...ok, message: 'x'.repeat(2001) }).message).toBeDefined()
    expect(validateContact({ ...ok, message: 'x'.repeat(2000) }).message).toBeUndefined()
  })
  it('counts only real content, not padding', () => {
    expect(validateContact({ ...ok, message: '          a          ' }).message).toBeDefined()
  })
  it('requires a name and a valid email', () => {
    expect(Object.keys(validateContact({ name: ' ', email: 'bad', message: ok.message })).sort()).toEqual(['email', 'name'])
  })
})
