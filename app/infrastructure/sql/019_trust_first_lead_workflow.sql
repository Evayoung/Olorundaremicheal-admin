-- Trust-first research and contact workflow for Signal Hunter.
-- Existing leads remain valid; human verification dates are intentionally nullable.

alter table public.leads
    add column if not exists observed_at timestamptz,
    add column if not exists evidence_url text not null default '',
    add column if not exists fit_note text not null default '',
    add column if not exists offer_key text not null default '',
    add column if not exists contact_route text not null default 'unknown',
    add column if not exists contact_route_detail text not null default '',
    add column if not exists next_action text not null default '',
    add column if not exists next_action_at timestamptz,
    add column if not exists do_not_contact boolean not null default false,
    add column if not exists suppression_reason text not null default '',
    add column if not exists suppressed_at timestamptz,
    add column if not exists qualified_at timestamptz,
    add column if not exists qualification jsonb not null default '{}'::jsonb;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'leads_contact_route_check'
          and conrelid = 'public.leads'::regclass
    ) then
        alter table public.leads
            add constraint leads_contact_route_check
            check (contact_route in ('unknown', 'email', 'whatsapp', 'phone', 'referral', 'public_form', 'platform', 'other'));
    end if;

    if not exists (
        select 1 from pg_constraint
        where conname = 'leads_qualification_object_check'
          and conrelid = 'public.leads'::regclass
    ) then
        alter table public.leads
            add constraint leads_qualification_object_check
            check (jsonb_typeof(qualification) = 'object');
    end if;
end $$;

create index if not exists idx_leads_next_action_due
    on public.leads (next_action_at asc)
    where next_action_at is not null and do_not_contact = false;

create index if not exists idx_leads_offer_status
    on public.leads (offer_key, status)
    where offer_key <> '';
