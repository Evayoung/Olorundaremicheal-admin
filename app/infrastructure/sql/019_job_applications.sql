-- Job Application Studio persistence table.
create table if not exists public.job_applications (
    id uuid primary key default gen_random_uuid(),
    lead_id uuid references public.leads(id) on delete set null,
    role_title text not null,
    company text not null default '',
    recipient_email text not null default '',
    source_url text not null default '',
    job_description text not null default '',
    email_subject text not null default '',
    email_body text not null default '',
    cover_letter text not null default '',
    status text not null default 'draft'
        check (status in ('draft', 'sent', 'replied', 'interview', 'archived')),
    sent_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_job_applications_created on public.job_applications (created_at desc);

drop trigger if exists set_job_applications_updated_at on public.job_applications;
create trigger set_job_applications_updated_at
before update on public.job_applications
for each row execute function public.set_updated_at();

alter table public.job_applications enable row level security;
revoke all on public.job_applications from public, anon, authenticated;
grant all on public.job_applications to service_role;
drop policy if exists "Service role manages job applications" on public.job_applications;
create policy "Service role manages job applications"
on public.job_applications for all to service_role using (true) with check (true);
