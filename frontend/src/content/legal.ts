/**
 * DRAFT legal documents. They are written to match what the product does, but they have NOT been
 * reviewed by a lawyer, are not in force, and must not be presented as legally valid. Text in
 * [SQUARE BRACKETS] is a fact only the business or its lawyer can supply.
 *
 * The version string must equal CURRENT_TERMS_VERSION in backend/app/core/config.py, because it is
 * stored with each account's consent.
 */

export const LEGAL_VERSION = '2026-12-draft'

export const DRAFT_BANNER =
  'DRAFT. This document has not been reviewed by a lawyer and is not in force. It describes how we intend the service to work, and it will change before launch.'

export interface LegalSection {
  heading: string
  paragraphs?: string[]
  bullets?: string[]
}

export interface LegalDocument {
  slug: 'terms' | 'privacy' | 'cookies' | 'retention'
  title: string
  summary: string
  sections: LegalSection[]
}

const CONTACT = 'Contact us at [SUPPORT EMAIL ADDRESS].'

export const PRIVACY: LegalDocument = {
  slug: 'privacy',
  title: 'Privacy Policy',
  summary: 'What personal data SpeakMaster AI collects, why, who it is shared with, how long it is kept, and the choices you have.',
  sections: [
    {
      heading: 'Who we are',
      paragraphs: [
        'SpeakMaster AI is operated by [COMPANY LEGAL NAME], [REGISTERED ADDRESS] ("we", "us"). We decide how and why your personal data is used, which makes us the controller of that data.',
        CONTACT,
      ],
    },
    {
      heading: 'What we collect',
      bullets: [
        'Account data: your email address, your name, a hashed version of your password (we never store the password itself), and the dates you accepted the Terms and confirmed you are 16 or older.',
        'Learning profile: your first language, English level, IELTS plans (status, module, target band, exam date), study time, goals, accent preference and retention choice.',
        'Your speaking practice, once those features open: audio recordings of your answers, transcripts, the feedback and scores we generate, grammar and vocabulary items, and your progress. A voice recording is personal data, and it can identify you.',
        'Technical data: your IP address, browser and device type for each login session, and security and activity logs.',
        'Messages you send us through the contact form.',
        'Payment data, once paid plans open: handled by our payment provider. We do not receive or store your full card number.',
      ],
    },
    {
      heading: 'Why we use it',
      bullets: [
        'To provide the service you asked for: create your account, run practice sessions, generate feedback and track your progress.',
        'To keep the service secure: prevent abuse, detect fraud, and protect accounts.',
        'To communicate with you: verification and password emails, security notices, and replies to your messages. Reminder emails only if you turn them on.',
        'To meet legal obligations, such as keeping payment records.',
        'To improve the service using aggregated, non-identifying statistics.',
      ],
      paragraphs: ['[LEGAL BASES: the lawyer should state the legal basis for each purpose for each region we serve.]'],
    },
    {
      heading: 'What we do not do',
      bullets: [
        'We do not sell your personal data.',
        'We do not use your recordings or transcripts to train AI models.',
        'We do not show advertising or use advertising cookies.',
        'Scores and feedback are practice estimates to help you learn. We do not use them to make decisions about you that have legal or similarly significant effects.',
      ],
    },
    {
      heading: 'Who receives your data',
      paragraphs: [
        'We use service providers (processors) who handle data on our instructions. When speaking features open, we expect these to include providers of speech-to-text, language model, text-to-speech and pronunciation assessment services, which may include OpenAI, Deepgram and Microsoft Azure. [PROVIDER LIST AND LOCATIONS: confirm before launch, including each provider\'s data retention and training terms.]',
        'We also use providers for hosting, email delivery, error monitoring, and payments. [LIST AND LOCATIONS.]',
        'We may disclose data if the law requires it, or to protect people from harm.',
        'If you sign in with Google, Google tells us your name and verified email address. Google handles your sign-in under its own policy.',
      ],
    },
    {
      heading: 'International transfers',
      paragraphs: ['Our providers may process data in countries other than yours. [TRANSFER MECHANISMS AND SAFEGUARDS: the lawyer should complete this for each region.]'],
    },
    {
      heading: 'How long we keep it',
      paragraphs: ['See the Data Retention Policy for the full schedule. In short: recordings are kept for the period you choose (90 days by default, between 0 and 365), and your account data is kept until you delete your account.'],
    },
    {
      heading: 'Your choices and rights',
      bullets: [
        'Access and export: download a copy of your data from Settings.',
        'Correction: edit your profile and preferences in Settings.',
        'Deletion: delete your account from Settings. Deletion takes effect after a [14]-day waiting period, during which you can cancel.',
        'Recordings: delete individual recordings at any time, and set how long they are kept.',
        'Withdraw consent and object: contact us. [RIGHTS BY REGION: the lawyer should list the rights that apply, and how to complain to a regulator.]',
      ],
    },
    {
      heading: 'Children',
      paragraphs: [
        'SpeakMaster AI is for people aged 16 and over. We ask you to confirm your age when you register, and we do not ask for your date of birth. If we learn that an account belongs to someone under 16, we will delete it. [AGE LIMIT: confirm the right limit for each region.]',
      ],
    },
    {
      heading: 'Security',
      paragraphs: [
        'We protect your data with measures including encrypted connections, hashed passwords, access controls, and limits on who can see recordings. No system is perfectly secure. If a breach affects your data, we will tell you as the law requires.',
      ],
    },
    {
      heading: 'Changes to this policy',
      paragraphs: ['We will post changes here and, for significant changes, tell you by email before they apply.'],
    },
    { heading: 'Contact', paragraphs: [CONTACT] },
  ],
}

export const TERMS: LegalDocument = {
  slug: 'terms',
  title: 'Terms of Service',
  summary: 'The rules for using SpeakMaster AI.',
  sections: [
    {
      heading: 'Agreeing to these terms',
      paragraphs: ['By creating an account or using SpeakMaster AI you agree to these Terms and to the Privacy Policy. If you do not agree, do not use the service. The service is operated by [COMPANY LEGAL NAME].'],
    },
    {
      heading: 'Who can use it',
      bullets: ['You must be 16 or older.', 'You must give accurate information and keep your password private.', 'You are responsible for activity on your account. Tell us if you think someone else has access.'],
    },
    {
      heading: 'What the service is, and is not',
      bullets: [
        'SpeakMaster AI is a practice tool for spoken English, including IELTS Speaking practice.',
        'All scores and feedback are AI-generated practice estimates. They are not official IELTS scores, and they do not predict the result you will get in a real test.',
        'AI can make mistakes. It may mis-hear you, misjudge your level or suggest a wrong correction. Use feedback as guidance, and check important points with a teacher.',
        'We are not affiliated with, or endorsed by, the organisations that own and run the IELTS test.',
        'We do not guarantee any improvement or exam result.',
      ],
    },
    {
      heading: 'Acceptable use',
      paragraphs: ['You agree not to:'],
      bullets: [
        'break the law, or use the service to harass, threaten or abuse anyone',
        'upload audio of other people without their permission',
        'try to break, probe or overload the service, or get around its limits and security',
        'use automated tools to access the service, or resell or share your account',
        'use the service to build a competing product or to extract our content in bulk',
      ],
    },
    {
      heading: 'Your content',
      paragraphs: [
        'You own your recordings and the text you submit. You give us a limited licence to store and process them for the sole purpose of providing the service to you, including sending them to our processors. We do not use your recordings to train AI models. You can delete recordings, or your whole account, at any time.',
      ],
    },
    {
      heading: 'Plans, limits and payment',
      bullets: [
        'The Free plan, and any paid plan, has usage limits. We set them to keep the service sustainable, and we may change them. We will give notice before changes that reduce what a paid plan includes.',
        'Paid plans are not available yet. [BILLING TERMS: when paid plans open, the lawyer must add price display, taxes, automatic renewal disclosures, how to cancel, refund rules, failed payments and dispute handling.]',
      ],
    },
    {
      heading: 'Our content and trademarks',
      paragraphs: ['The service, its software and its original content belong to us or our licensors. "IELTS" is a trademark of its owners and is used here only to describe the test the practice relates to.'],
    },
    {
      heading: 'Service changes and availability',
      paragraphs: ['We work to keep the service available, but we do not promise it will always be uninterrupted or error free. We may add, change or remove features. Some features rely on third-party AI services that may be unavailable.'],
    },
    {
      heading: 'Ending your account',
      paragraphs: ['You can delete your account from Settings at any time. We may suspend or close an account that breaks these Terms or puts others at risk, and we will explain why when we can.'],
    },
    {
      heading: 'Disclaimers and liability',
      paragraphs: ['[WARRANTY DISCLAIMER AND LIMITATION OF LIABILITY: the lawyer must draft these to be enforceable and fair in each region. Nothing here limits rights that cannot be limited by law.]'],
    },
    {
      heading: 'Governing law and disputes',
      paragraphs: ['[GOVERNING LAW, COURTS AND DISPUTE PROCESS: to be completed by the lawyer.]'],
    },
    {
      heading: 'Changes to these terms',
      paragraphs: ['We will tell you about material changes before they apply. If you keep using the service after that, the new Terms apply.'],
    },
    { heading: 'Contact', paragraphs: [CONTACT] },
  ],
}

export const COOKIES: LegalDocument = {
  slug: 'cookies',
  title: 'Cookie Policy',
  summary: 'The cookies and similar storage this site uses.',
  sections: [
    {
      heading: 'What we use today',
      paragraphs: ['SpeakMaster AI uses one cookie, and it is essential. It keeps you signed in.'],
      bullets: [
        'Name: sm_refresh. Purpose: keeps your login session. It is HttpOnly (scripts cannot read it), sent only to our sign-in endpoints, and lasts up to 30 days or until you log out.',
      ],
    },
    {
      heading: 'What we do not use',
      bullets: ['No advertising cookies.', 'No analytics or tracking cookies.', 'No login tokens in browser storage. Your short-lived access token is kept in memory and disappears when you close the tab.'],
    },
    {
      heading: 'Third parties',
      paragraphs: ['If you choose to sign in with Google, you are sent to Google, which sets its own cookies under its own policy. When paid plans open, our payment provider will set cookies on its checkout pages. [CONFIRM AT LAUNCH.]'],
    },
    {
      heading: 'If this changes',
      paragraphs: ['If we ever add analytics or other non-essential cookies, we will ask for your consent first, and update this page.'],
    },
    { heading: 'Contact', paragraphs: [CONTACT] },
  ],
}

export const RETENTION: LegalDocument = {
  slug: 'retention',
  title: 'Data Retention Policy',
  summary: 'How long we keep each kind of data, and when it is deleted.',
  sections: [
    {
      heading: 'Principles',
      bullets: ['We keep data only as long as we need it for the reason we collected it.', 'You control your recordings. You can delete them, or shorten how long we keep them.', 'When you delete your account, your data is deleted, except the records we must keep by law.'],
    },
    {
      heading: 'Schedule',
      bullets: [
        'Audio recordings: kept for the period you choose in Settings, 90 days by default and between 0 and 365. They are deleted when that period ends, when you delete them, or when your account is deleted.',
        'Transcripts, feedback and progress: kept while your account exists, because your progress history depends on them. You can delete individual sessions.',
        'Account and profile data: kept until you delete your account.',
        'Login sessions: kept until they expire or you end them. Expired sessions are removed after 30 days.',
        'Email and password-reset links: removed 7 days after they expire or are used.',
        'Security and activity logs: kept for [24 months], then removed. When you delete your account, personal identifiers are removed from them.',
        'Payment records: kept for the period required by law [PERIOD: to be confirmed with an accountant for each country], without a link to your account after you delete it.',
        'Contact-form messages: kept for [PERIOD] in our support mailbox.',
      ],
    },
    {
      heading: 'Deleting your account',
      paragraphs: ['When you ask to delete your account, it is switched off straight away and every device is logged out. We keep it for [14] days in case you change your mind, and you can cancel using the link we email you. After that it is deleted permanently, including your recordings.'],
    },
    {
      heading: 'Backups',
      paragraphs: ['Deleted data can remain in encrypted backups for up to [30] days until they expire. We do not restore deleted accounts from backups, and if a backup is ever restored we repeat the deletions made since it was taken.'],
    },
    {
      heading: 'Service providers',
      paragraphs: ['Providers that process your recordings for us keep data according to the terms we have with them. [CONFIRM EACH PROVIDER\'S RETENTION PERIOD, AND THAT WE HAVE OPTED OUT OF TRAINING USE, BEFORE LAUNCH.]'],
    },
    { heading: 'Contact', paragraphs: [CONTACT] },
  ],
}

export const LEGAL_DOCUMENTS: ReadonlyArray<LegalDocument> = [TERMS, PRIVACY, COOKIES, RETENTION]

export function findLegalDocument(slug: string): LegalDocument | undefined {
  return LEGAL_DOCUMENTS.find((d) => d.slug === slug)
}

/** Every [BRACKETED] placeholder in a document, so reviewers can see what is still open. */
export function placeholdersIn(doc: LegalDocument): string[] {
  const text = [doc.summary, ...doc.sections.flatMap((s) => [s.heading, ...(s.paragraphs ?? []), ...(s.bullets ?? [])])].join('\n')
  return text.match(/\[[A-Z0-9][^\]]*\]/g) ?? []
}
