# Signal Hunter: Trust-First Client Pipeline Plan

## Goal

Use Signal Hunter to support a small, deliberate client-development experiment: roughly 8–10 researched prospects per week, a handful of individually reviewed contacts, and visible progress from first conversation to a scoped discovery or proposal. A target such as 2–4 paid projects in two or three weeks, or five in a month, is an ambition to measure, not an outcome the software can promise. Qualified conversations, proposals, reply rate, and next actions are the controllable measures.

The product should help Micheal find, understand, and follow up with suitable prospects in Nigeria and abroad. Geography must not be used as a proxy for budget, credibility, or willingness to pay.

## Implementation checkpoint — 15 December 2026

The local implementation now includes migrations `019_trust_first_lead_workflow.sql`, `020_lead_activity_and_reply.sql`, and `021_lead_conversion_backlinks.sql`. The first adds editable evidence, fit, contact route, next action, qualification and suppression fields, and optional website scanning for manual leads. The second adds a privacy-minimized event timeline and a lock for explicit declined/do-not-contact replies. AI outreach requires dated evidence, a human-written fit note, and a selected offer; the prompt excludes scraped signals, freeform notes, phone, location, and email. Drafting and logging check suppression server-side. The event history supports a maximum of one follow-up after the initial note, resetting only after a recorded reply. Declined and do-not-contact replies are archived and cannot be unsuppressed through the ordinary status editor. The third migration stores source lead IDs on discovery and deal records, backfills existing lead pointers, and adds indexes. Lead conversion links are conditional and idempotent; retries recover an existing child row by its source lead ID if the lead backlink write previously failed. Lead detail, discovery detail, and deal views provide navigation back to the related record.

The `/leads` overview shows a Lagos-time, seven-day activity and funnel summary from the latest 150 leads, with filters for offer, audience, and acquisition source. It reports reviewed, contacted, replied, qualified, discovery, proposal, signed, paid, lost, and median matched reply time; ratios disclose their denominators and show when there is not enough data. A bounded next-action queue separates overdue, today, and upcoming actions. Actions can be completed through a CSRF-protected route and are excluded from the queue until the action/date changes; archived, converted, and suppressed prospects are excluded. Counts remain a recent sample, not whole-database analytics.

The follow-up to the independent clone review preserves non-website evidence during rescans and refuses to replace it when a lead has no website; duplicate manual entries now keep existing status, notes, and history. Website heuristics no longer reward missing URLs, require an actionable contact link/form for CTA detection, and avoid calling sparse JavaScript-rendered HTML a thin site. Outreach context is serialized as untrusted JSON, delete error messages are URL-encoded, and BeautifulSoup is declared directly in both dependency manifests. Job-feed adapters now keep only explicit contract/freelance/consulting matches where the source exposes that detail, import no guessed fit score, and do not extract emails from HN comments. Google Places hunts are paused at both the route and repository boundary until an attributed, transient review flow is designed; this avoids saving provider business details in the lead table. The current official [Places API policies](https://developers.google.com/maps/documentation/places/web-service/policies) prohibit copying and saving business names, addresses, and reviews outside the Services, subject to specific exceptions such as Place IDs. Website fetches remain bounded to short timeouts and a single redirect.

The existing `lead_sources` table now powers Saved Hunts / ICP Presets. Presets can be created, edited, enabled, paused, and manually run; supported source imports retain `source_id`, deduplicate on `external_key`, and update `last_run_at`, including empty or failed runs. There is no cron endpoint or sending path. Lead detail records proposal sent, project signed, project paid, and lost events explicitly; a lost event requires a reason, signed/paid changes pipeline status, and duplicate terminal outcomes are idempotent.

The user reports that migrations `019`, `020`, and `021` have been applied. Read-only PostgREST schema probes from the configured local environment returned `leads=ready`, `discovery=ready`, and `deals=ready`; no live prospect rows were read or changed. Code and test evidence do not replace authenticated browser, provider-policy, deployment, or production-workflow verification.

Still open before the experiment is operationally complete: confirm a real project and permission for a publishable proof asset; configure each offer's buyer, scope, deliverable, timeline, and pricing rule; and complete the manual 8-10 prospect experiment. Those facts cannot be fabricated by implementation. The retained `signal_score` is only a legacy sorting aid and is not a measure of fit or buying intent. CSV import/export and email enrichment remain deferred; a scheduled hunt endpoint remains deferred until its authentication, rate limits, idempotency, audit, caps, and failure reporting are designed.

## Recommended product shape

Keep `/leads` as a private, service-role-backed workspace. Turn it from a signal-score list into a reviewed prospect pipeline with four visible questions on every lead:

1. **Why this prospect?** A concise, human-checked observation with a source URL and date checked.
2. **What is the fit?** The selected service/offer and a short fit note, not an opaque AI score.
3. **What happens next?** A next action, due date, and contact route.
4. **May I contact them?** A clear do-not-contact/suppression state that blocks draft/log actions and is retained if the lead is archived.

Keep AI limited to editable drafts based on the selected, verified observation and selected offer. The user reviews and sends manually. Do not add autonomous sending, bulk outreach, LinkedIn scraping, or broad lead scraping.

## Delivery phases

### Phase 0 — Offer and proof configuration

Before schema work, choose no more than two initial audiences from existing credible work (education and operations workflows are candidates) and define two or three concrete problems, for example:

- Replace spreadsheet/WhatsApp workflows with a simple internal tool.
- Build a portal or dashboard for a school, service business, or small team.
- Connect existing systems and add a human-reviewed AI step.

For each offer, record the intended buyer, the pain it addresses, a small first engagement, the deliverable, timeline, and pricing rule. Pricing and any fee-credit arrangement must be explicitly configured by Micheal; do not hard-code amounts or promise a credit. Select one real project to turn into a short proof asset: situation, work delivered, verifiable result, and permission to publish. Reuse the existing public Projects/case-study workflow where suitable instead of creating a second portfolio CMS.

**Exit checks:** two or three offers have clear scope and fit criteria; at least one proof asset is factual and publishable; no result or client claim is invented.

### Phase 1 — Evidence-backed lead workflow

Add a forward migration after `018_leads_pipeline.sql` (do not edit an already-applied migration) for a small set of review fields on `leads`:

- `observed_at timestamptz`, `evidence_url text`, and `fit_note text`;
- `offer_key text` or a constrained reference to a saved offer;
- `contact_route text` with a small allowed set and optional user-entered route detail;
- `next_action text`, `next_action_at timestamptz`;
- `do_not_contact boolean not null default false`, `suppression_reason text`, and `suppressed_at timestamptz`;
- `qualified_at timestamptz` and a compact qualification result (need, decision access, budget/range, timing, next step), with unknown values kept distinct from “no.”

Use existing `signals` as sourced observations where possible, but do not treat scraped/rating heuristics as confirmed buying intent. Keep the existing aggregate `signal_score` for sorting only; show the reason and evidence beside it. Add validation and bounded text/JSON lengths in the repository, with checks and indexes only where a real query needs them. Do not store unnecessary personal data.

Update the lead detail and cards to prioritize evidence, fit, route, and next action. Add a compact qualification form only after a real conversation. A manual prospect should be addable without website scanning; scans remain opt-in and SSRF-protected.

**Exit checks:** migrations match repository reads/writes; manual leads can be saved without a scan; a prospect’s evidence, date checked, fit, route, and next action are visible and editable; suppression is visible and cannot be bypassed by generation or logging; existing discovery/deal conversion links continue to work.

### Phase 2 — Saved ICPs and careful research intake

Use the existing `lead_sources` table as **Saved Hunts / ICP Presets**, with a user-facing name, audience, offer, keywords, geography, and enabled state. Rename the UI concept if helpful; keep provider configuration private. A preset should create a review queue, not automatically contact anyone.

For the first release, prioritize manual/referral entry and publicly posted requests for help. Treat Google Places as transient discovery: do not persist full provider listings or reuse provider content beyond its allowed terms. Before implementing any scheduled job, verify the current provider terms and exact fields retained. Keep external fetches timeout-bounded, capped, and SSRF-safe.

Defer `/api/cron/hunt-leads` until saved presets, authentication, rate limits, an idempotency key, run audit, per-source caps, and failure reporting exist. If later added, the endpoint should only enqueue/import candidate records; it must never send outreach.

**Exit checks:** presets can be created, edited, disabled, and run manually; every imported row records its source and is deduplicated; failed/missing providers yield a useful status; no scheduled or provider path can send contact.

### Phase 3 — Human-reviewed outreach and follow-up

Improve the AI prompt and UI to use only the prospect’s selected verified observation, offer, and minimal relevant contact context. The prompt should avoid invented facts, pressure, assumed budgets, nationality stereotypes, and unverifiable claims. Generate separate editable WhatsApp/email drafts; do not send them. Mark a draft distinctly from a sent contact.

Add one configurable follow-up due date and a clear “stop contacting” action. Logging a contact should record channel, timestamp, and reviewed message; it may advance the pipeline to contacted. A reply should support “interested,” “not now,” “declined,” and “do not contact,” with the last option setting suppression. Suppressed leads remain searchable for safety but cannot be contacted through the application.

Use a visible local-time date and a single reminder queue (due/overdue/complete), not background email reminders in the first release. Provide concise Nigeria and international wording examples as editable templates, not automatic country-based rules.

**Exit checks:** generated text remains editable; no network send path exists; suppression is checked server-side on every generate/log action; one follow-up can be scheduled and completed; declined/opt-out leads cannot be reactivated accidentally; the contact log is auditable and bounded.

### Phase 4 — Conversion tracking and experiment review

Preserve automatic `linked_discovery_id` and `linked_deal_id` updates after a successful conversion. Add source-lead visibility in discovery/deal views and make retries idempotent. Do not mark a lead “won” merely because a discovery form or deal draft was created; use explicit pipeline events for qualified conversation, proposal, signed/paid, and lost.

Add a small weekly review summary: researched, contacted, replied, qualified, discovery calls, proposals, signed projects, median time to reply, and reasons declined/lost. Filter by audience, offer, and acquisition source. Show counts and denominators; avoid claiming causality from a few observations.

**Exit checks:** conversions point back to their lead; retries do not create duplicate links; pipeline metrics reconcile to underlying records; unknown and zero are distinguishable; a test run can be reviewed without relying on a large analytics stack.

## Data import/export and resource limits

CSV import/export is useful after the reviewed fields stabilize. Start with a streaming CSV path (`csv.DictReader`/`DictWriter`), strict allow-listed columns, row-by-row validation, capped file size/row count, deduplication through `external_key`, and a dry-run preview. Do not load an unbounded file into memory on the 512 MB service tier. Export only the user’s filtered records and exclude secrets/provider payloads.

Email enrichment/verification is deferred. If added, make it an explicit per-lead action through a replaceable provider adapter, store provider and check time plus a confidence/result, minimize sent PII, respect provider terms, and never treat “valid mailbox” as consent to contact. Keep batch size small and bounded.

## Security, privacy, and UX constraints

- All lead routes remain authenticated and all mutations retain session-bound CSRF and same-origin checks, including HTMX.
- Every dynamic text value remains escaped; all links to prospect-supplied URLs allow only HTTP(S) and use `rel="noopener noreferrer"` when opening a new tab.
- Continue public-IP validation, redirect revalidation, DNS/IP pinning, content-size caps, and timeouts for website fetches.
- Give the user deletion/export controls and a retention rule for stale, unresponsive prospect data. Keep suppression minimal and preserve only what is needed to prevent re-contact.
- Do not bulk message, auto-send, scrape LinkedIn, infer sensitive traits, or promise guaranteed projects.
- Keep modal markup outside animated/transform containers. Use shared Faststrap components where their installed 0.10.3 API supports the interaction. Check contrast, focus order, target size, and HTMX error-state preservation in actual phone and desktop browsers before release.

## Test and release gates

For each phase, add focused repository, route, migration-shape, and security tests before UI tests. Cover session/CSRF on every mutation, suppression enforcement, bad/missing evidence, source dedupe, conversion linkage, provider failure, export limits, and no-send behavior. Run the project suite and migration checks.

Then run authenticated browser checks at 375 px, 768 px, and 1280 px or wider, including dark/light themes, lead list with several synthetic records, detail page, Add Lead modal open/close and page scroll, filters, validation failures preserving form data, status/notes, outreach draft/log, discovery/deal prefill, and keyboard/focus/contrast. Browser screenshots and checks are UI evidence only; deployment and production data safety need separate release verification.

## Recommended first implementation slice

Implement Phase 0 decisions and the Phase 1 schema/repository/UI together, then one short manual experiment before adding more providers. Acceptance for that slice is: two chosen offers, one publishable proof asset, 8–10 reviewed prospects entered in a week, each with a dated evidence note and next action, a handful of individually approved drafts, one follow-up at most unless the prospect responds, a working do-not-contact control, and a weekly funnel summary. Decide whether the workflow creates qualified conversations and proposals before building cron, enrichment, or broader integrations.
