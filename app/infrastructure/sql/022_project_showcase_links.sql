-- Add project-specific destinations and accessible image descriptions.
alter table public.projects
    add column if not exists github_url text not null default '',
    add column if not exists live_url text not null default '',
    add column if not exists image_alt text not null default '';
