# Legal documents (drafts)

_The open-items list below was generated from `frontend/src/content/legal.ts` on 2026-12-15. Regenerate it when the text changes._

These are **drafts that have not been reviewed by a lawyer and are not in force.** They describe how the service is designed to work. The register page links to them so people can read what they would agree to, and every page shows a "Draft, not in force" notice.

**Where they live:** `frontend/src/content/legal.ts`, as structured text rendered by `LegalPage`. The version string (`2026-12-draft`) equals `CURRENT_TERMS_VERSION` in the backend, which stores it with each account's consent. Change both together when the text changes.

**Before public launch** a qualified lawyer must review and complete every document, for each region served (Bangladesh, India, Pakistan, Nepal, Southeast Asia, and international users), and the notice must then be removed deliberately. Until then, no one should describe the product as legally compliant.

## Open items left in the text

Each item below is written in `[SQUARE BRACKETS]` in the document, because only the business or its lawyer can supply it.

### Terms of Service (5)

- COMPANY LEGAL NAME
- BILLING TERMS: when paid plans open, the lawyer must add price display, taxes, automatic renewal disclosures, how to cancel, refund rules, failed payments and dispute handling.
- WARRANTY DISCLAIMER AND LIMITATION OF LIABILITY: the lawyer must draft these to be enforceable and fair in each region. Nothing here limits rights that cannot be limited by law.
- GOVERNING LAW, COURTS AND DISPUTE PROCESS: to be completed by the lawyer.
- CONTACT

### Privacy Policy (10)

- COMPANY LEGAL NAME
- REGISTERED ADDRESS
- LEGAL BASES: the lawyer should state the legal basis for each purpose for each region we serve.
- PROVIDER LIST AND LOCATIONS: confirm before launch, including each provider\'s data retention and training terms.
- LIST AND LOCATIONS.
- TRANSFER MECHANISMS AND SAFEGUARDS: the lawyer should complete this for each region.
- 14
- RIGHTS BY REGION: the lawyer should list the rights that apply, and how to complain to a regulator.
- AGE LIMIT: confirm the right limit for each region.
- CONTACT

### Cookie Policy (2)

- CONFIRM AT LAUNCH.
- CONTACT

### Data Retention Policy (7)

- 24 months
- PERIOD: to be confirmed with an accountant for each country
- PERIOD
- 14
- 30
- CONFIRM EACH PROVIDER\'S RETENTION PERIOD, AND THAT WE HAVE OPTED OUT OF TRAINING USE, BEFORE LAUNCH.
- CONTACT

## Topics the lawyer should look at first

- Voice recordings as personal data, retention, deletion and consent wording.
- Data processors and transfers: OpenAI, Deepgram and Microsoft Azure are expected, and each one's retention and training terms must be confirmed.
- Legal basis for each purpose, and user rights, by region.
- The age limit of 16, and how it is confirmed.
- The 14-day deletion grace period, backup retention, and payment-record retention.
- Auto-renewal, cancellation, refunds, taxes and disputes, once paid plans open.
- Limitation of liability and governing law.
