-- 이 PC의 플레이어만 공용 곡 목록을 수정할 수 있습니다.
create table if not exists public.offset_catalog (
 id integer primary key check (id = 1),
 owner_id uuid not null references auth.users(id),
 songs jsonb not null default '[]'::jsonb check (jsonb_typeof(songs) = 'array'),
 updated_at timestamptz not null default now()
);
alter table public.offset_catalog enable row level security;
drop policy if exists "catalog public read" on public.offset_catalog;
create policy "catalog public read" on public.offset_catalog for select to anon, authenticated using (true);
drop policy if exists "catalog owner insert" on public.offset_catalog;
create policy "catalog owner insert" on public.offset_catalog for insert to authenticated with check ((select auth.uid()) = '63d794df-aea2-4563-819e-3c3426aa7cc0'::uuid and owner_id = (select auth.uid()));
drop policy if exists "catalog owner update" on public.offset_catalog;
create policy "catalog owner update" on public.offset_catalog for update to authenticated using ((select auth.uid()) = '63d794df-aea2-4563-819e-3c3426aa7cc0'::uuid and owner_id = (select auth.uid())) with check ((select auth.uid()) = '63d794df-aea2-4563-819e-3c3426aa7cc0'::uuid and owner_id = (select auth.uid()));
grant select on public.offset_catalog to anon, authenticated;
grant insert, update on public.offset_catalog to authenticated;
