/**
 * All public marketing copy. Kept as data so tests can scan every string for claims this product
 * must never make (see marketing.test.ts and docs/PRD.md section 1).
 */

export const SCORE_DISCLAIMER = 'AI-generated practice estimate — not an official IELTS score.'

export const AFFILIATION_NOTICE =
  'SpeakMaster AI is an independent practice tool. It is not affiliated with, or endorsed by, the organisations that own and run the IELTS test.'

export interface Feature {
  title: string
  body: string
  /** Honest availability. Anything not built yet says so. */
  status: 'available' | 'coming'
}

export const FEATURES: ReadonlyArray<Feature> = [
  { title: 'IELTS Speaking mock test', body: 'Practise all three parts with a timed cue card, then read a report with estimated band scores for each criterion.', status: 'coming' },
  { title: 'AI speaking tutor', body: 'Talk about everyday topics, work, travel or debate. The tutor adjusts to your level and corrects what matters.', status: 'coming' },
  { title: 'Pronunciation Lab', body: 'See which words and sounds to practise. Where phoneme-level feedback is not available for an accent, we say so.', status: 'coming' },
  { title: 'Grammar and vocabulary', body: 'Corrections come from your own speaking, with the rule explained, and useful words go into a notebook you review.', status: 'coming' },
  { title: 'Daily practice', body: 'A short set of tasks sized to the time you have, from five minutes to an hour.', status: 'coming' },
  { title: 'Progress tracking', body: 'Estimated scores and measured practice time are shown separately, so you can see real change.', status: 'coming' },
  { title: 'Your plan and goals', body: 'Tell us your level, target band and exam date. Your dashboard is built from that.', status: 'available' },
  { title: 'You control your data', body: 'Export what we hold about you, or delete your account, from Settings.', status: 'available' },
]

export const HOW_IT_WORKS: ReadonlyArray<{ title: string; body: string }> = [
  { title: 'Tell us your goal', body: 'Your level, your target band, your exam date and how long you can study each day.' },
  { title: 'Speak', body: 'Answer questions out loud, in a mock test or in conversation with the tutor.' },
  { title: 'Get specific feedback', body: 'Quoted examples from your own answers, the corrected version, and what to practise next.' },
  { title: 'Track your change', body: 'Compare like with like over time, with estimates clearly marked as estimates.' },
]

export const IELTS_PARTS: ReadonlyArray<{ part: string; title: string; body: string }> = [
  { part: 'Part 1', title: 'Introduction and interview', body: 'Short questions about familiar topics such as your hometown, studies, work and hobbies.' },
  { part: 'Part 2', title: 'Individual long turn', body: 'You get a cue card, one minute to prepare with notes, and up to two minutes to speak.' },
  { part: 'Part 3', title: 'Two-way discussion', body: 'More abstract questions linked to your Part 2 topic, getting deeper as you answer.' },
]

export const IELTS_CRITERIA: ReadonlyArray<{ name: string; body: string }> = [
  { name: 'Fluency and coherence', body: 'How smoothly and logically you speak, and how you link ideas.' },
  { name: 'Lexical resource', body: 'The range and precision of your vocabulary.' },
  { name: 'Grammatical range and accuracy', body: 'The variety of your sentence structures and how correct they are.' },
  { name: 'Pronunciation', body: 'How easy you are to understand, including stress, rhythm and intonation.' },
]

export const SCORING_HONESTY: ReadonlyArray<string> = [
  'Every score is an AI-generated practice estimate. It is not an official IELTS result and it does not predict your test band.',
  'We use the public IELTS band descriptors as a guide. We do not claim to replicate an examiner.',
  'Pronunciation is only scored when the technology can measure it. Otherwise it is shown as not assessed, and the overall estimate says it used fewer criteria.',
  'Before we call our estimates reliable, we will compare them with qualified human raters and publish what we find, including where they disagree.',
]

export const ABOUT_PARAGRAPHS: ReadonlyArray<string> = [
  'SpeakMaster AI helps people practise speaking English, including for the IELTS Speaking test. Speaking is the skill that is hardest to practise alone, because you need someone to listen, and someone to tell you what to fix.',
  'We build for learners in Bangladesh, India, Pakistan, Nepal and Southeast Asia, and for English learners anywhere. That means being clear about what the tool can and cannot do, keeping the cost fair, and keeping your recordings and data under your control.',
  'The product is under active development. This site shows what exists today and what is coming, and we mark the difference.',
]

export const CONTACT_INTRO =
  'Questions about the service, your account or your data? Send us a message and we will reply by email.'
