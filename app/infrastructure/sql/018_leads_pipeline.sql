-- Signal Hunter Lead Generator tables (lead_sources + leads).
-- Separate from public contact submissions; service_role managed only.

create table if not exists public.lead_sources (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    source_type text not null default 'remotive'
        check (source_type in ('remotive', 'remoteok', 'hn_freelance', 'github', 'google_places', 'manual')),
    query text not null default '',
    location text not null default '',
    target_service text not null default 'Full-Stack Web & AI Systems',
    active boolean not null default true,
    last_run_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.leads (
    id uuid primary key default gen_random_uuid(),
    source_id uuid references public.lead_sources(id) on delete set null,
    source_type text not null default 'manual'
        check (source_type in ('remotive', 'remoteok', 'hn_freelance', 'github', 'google_places', 'manual')),
    external_key text not null unique,
    business_name text not null,
    contact_name text not null default '',
    email text not null default '',
    phone text not null default '',
    website text not null default '',
    source_url text not null default '',
    location text not null default '',
    category text not null default '',
    signal_score integer not null default 0 check (signal_score >= 0 and signal_score <= 100),
    signals jsonb not null default '[]'::jsonb
        check (jsonb_typeof(signals) = 'array'),
    status text not null default 'new'
        check (status in ('new', 'researched', 'contacted', 'replied', 'converted', 'archived')),
    outreach_log jsonb not null default '[]'::jsonb
        check (jsonb_typeof(outreach_log) = 'array'),
    notes text not null default '',
    linked_discovery_id uuid,
    linked_deal_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_leads_score_created on public.leads (signal_score desc, created_at desc);
create index if not exists idx_leads_status_score on public.leads (status, signal_score desc);

drop trigger if exists set_lead_sources_updated_at on public.lead_sources;
create trigger set_lead_sources_updated_at
before update on public.lead_sources
for each row execute function public.set_updated_at();

drop trigger if exists set_leads_updated_at on public.leads;
create trigger set_leads_updated_at
before update on public.leads
for each row execute function public.set_updated_at();

alter table public.lead_sources enable row level security;
revoke all on public.lead_sources from public, anon, authenticated;
grant all on public.lead_sources to service_role;
drop policy if exists "Service role manages lead sources" on public.lead_sources;
create policy "Service role manages lead sources"
on public.lead_sources for all to service_role using (true) with check (true);

alter table public.leads enable row level security;
revoke all on public.leads from public, anon, authenticated;
grant all on public.leads to service_role;
drop policy if exists "Service role manages leads" on public.leads;
create policy "Service role manages leads"
on public.leads for all to service_role using (true) with check (true);
