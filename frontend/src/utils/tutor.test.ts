import { describe, expect, it } from 'vitest'

import { describeMissing, describeSessionState, describeTurnsLeft, isOpen, modeLabel } from './tutor'

describe('describeTurnsLeft', () => {
  it('stays quiet until the limit is close, then says how many are left', () => {
    expect(describeTurnsLeft(30)).toBe('')
    expect(describeTurnsLeft(5)).toBe('5 turns left in this conversation.')
    expect(describeTurnsLeft(1)).toBe('1 turn left in this conversation.')
  })
  it('says what to do at the limit', () => {
    expect(describeTurnsLeft(0)).toContain('End it and start another')
  })
})

describe('describeSessionState', () => {
  it('describes where each conversation stands', () => {
    expect(describeSessionState({ status: 'active', report_status: 'none' })).toBe('In progress')
    expect(describeSessionState({ status: 'abandoned', report_status: 'none' })).toBe('Left early')
    expect(describeSessionState({ status: 'ended', report_status: 'ready' })).toBe('Feedback ready')
    expect(describeSessionState({ status: 'ended', report_status: 'pending' })).toBe('Feedback being prepared')
    expect(describeSessionState({ status: 'ended', report_status: 'failed' })).toBe('No feedback')
    expect(describeSessionState({ status: 'ended', report_status: 'none' })).toBe('Ended')
  })
})

describe('small helpers', () => {
  it('names what is missing in plain words', () => {
    expect(describeMissing(['ai_model'])).toBe('the AI model')
  })
  it('finds a mode label and falls back to the id', () => {
    const modes = [{ id: 'casual' as const, label: 'Casual chat', description: 'x' }]
    expect(modeLabel(modes, 'casual')).toBe('Casual chat')
    expect(modeLabel(modes, 'travel')).toBe('travel')
  })
  it('knows which conversations are open', () => {
    expect(isOpen({ status: 'active' })).toBe(true)
    expect(isOpen({ status: 'ended' })).toBe(false)
  })
})
