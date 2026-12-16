-- Small, privacy-minimized event history for reliable follow-up and weekly review.
-- Full outbound draft text remains in outreach_log; activity_log stores event facts only.

alter table public.leads
    add column if not exists activity_log jsonb not null default '[]'::jsonb,
    add column if not exists suppression_locked boolean not null default false;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'leads_activity_log_array_check'
          and conrelid = 'public.leads'::regclass
    ) then
        alter table public.leads
            add constraint leads_activity_log_array_check
            check (jsonb_typeof(activity_log) = 'array');
    end if;
end $$;

-- Backfill a bounded, message-free activity timeline from existing fields.
-- The empty-array guard makes re-running this migration safe.
update public.leads as l
set activity_log = coalesce((
    select jsonb_agg(event_row.event order by event_row.event_time desc)
    from lateral (
        select jsonb_build_object(
            'type', 'outreach_sent',
            'channel', coalesce(item.entry ->> 'channel', 'unknown'),
            'outcome', 'sent',
            'occurred_at', coalesce(item.entry ->> 'sent_at', l.created_at::text)
        ) as event,
        coalesce(item.entry ->> 'sent_at', l.created_at::text) as event_time
        from jsonb_array_elements(l.outreach_log) as item(entry)

        union all

        select jsonb_build_object(
            'type', 'research_checked',
            'outcome', 'checked',
            'occurred_at', l.observed_at::text
        ), l.observed_at::text
        where l.observed_at is not null

        union all

        select jsonb_build_object(
            'type', 'qualified',
            'outcome', 'qualified',
            'occurred_at', l.qualified_at::text
        ), l.qualified_at::text
        where l.qualified_at is not null
    ) as event_row
), '[]'::jsonb)
where l.activity_log = '[]'::jsonb
  and (
      jsonb_array_length(l.outreach_log) > 0
      or l.observed_at is not null
      or l.qualified_at is not null
  );

create index if not exists idx_leads_suppression_locked
    on public.leads (do_not_contact, suppression_locked)
    where do_not_contact = true;
