-- Preserve source lead relationships on both sides of a successful conversion.
-- Nullable references keep ordinary/manual discovery and deal records unchanged.

alter table public.client_discovery_requests
    add column if not exists source_lead_id uuid
        references public.leads(id) on delete set null;

alter table public.client_deals
    add column if not exists source_lead_id uuid
        references public.leads(id) on delete set null;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'leads_linked_discovery_fk'
          and conrelid = 'public.leads'::regclass
    ) then
        alter table public.leads
            add constraint leads_linked_discovery_fk
            foreign key (linked_discovery_id)
            references public.client_discovery_requests(id)
            on delete set null not valid;
    end if;
    if not exists (
        select 1 from pg_constraint
        where conname = 'leads_linked_deal_fk'
          and conrelid = 'public.leads'::regclass
    ) then
        alter table public.leads
            add constraint leads_linked_deal_fk
            foreign key (linked_deal_id)
            references public.client_deals(id)
            on delete set null not valid;
    end if;
end $$;

update public.client_discovery_requests as d
set source_lead_id = l.id
from public.leads as l
where l.linked_discovery_id = d.id
  and d.source_lead_id is null;

update public.client_deals as d
set source_lead_id = l.id
from public.leads as l
where l.linked_deal_id = d.id
  and d.source_lead_id is null;

create index if not exists idx_client_discovery_source_lead
    on public.client_discovery_requests (source_lead_id)
    where source_lead_id is not null;

create index if not exists idx_client_deals_source_lead
    on public.client_deals (source_lead_id)
    where source_lead_id is not null;
