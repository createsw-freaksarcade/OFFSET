-- OFFSET leaderboard. Run once in the Supabase SQL editor.
create table if not exists public.offset_profiles (
    user_id uuid primary key references auth.users(id) on delete cascade,
    nickname text not null check (char_length(btrim(nickname)) between 1 and 20)
);
create table if not exists public.offset_scores (
    user_id uuid not null references public.offset_profiles(user_id) on delete cascade,
    song_id text not null check (char_length(song_id) between 1 and 120),
    chart_id text not null check (char_length(chart_id) between 1 and 500),
    score integer not null check (score between 0 and 100000),
    accuracy numeric(6,3) not null check (accuracy between 0 and 100),
    max_combo integer not null check (max_combo between 0 and 100000),
    played_at timestamptz not null default now(),
    primary key (user_id, song_id, chart_id)
);
create index if not exists offset_scores_ranking on public.offset_scores (song_id, chart_id, score desc, accuracy desc, played_at asc);
alter table public.offset_profiles enable row level security;
alter table public.offset_scores enable row level security;
drop policy if exists "profiles public read" on public.offset_profiles;
create policy "profiles public read" on public.offset_profiles for select to anon, authenticated using (true);
drop policy if exists "profiles owner insert" on public.offset_profiles;
create policy "profiles owner insert" on public.offset_profiles for insert to authenticated with check ((select auth.uid()) = user_id);
drop policy if exists "profiles owner update" on public.offset_profiles;
create policy "profiles owner update" on public.offset_profiles for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
drop policy if exists "scores public read" on public.offset_scores;
create policy "scores public read" on public.offset_scores for select to anon, authenticated using (true);
drop policy if exists "scores owner insert" on public.offset_scores;
create policy "scores owner insert" on public.offset_scores for insert to authenticated with check ((select auth.uid()) = user_id);
drop policy if exists "scores owner update" on public.offset_scores;
create policy "scores owner update" on public.offset_scores for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
grant select on public.offset_profiles, public.offset_scores to anon, authenticated;
grant insert, update on public.offset_profiles, public.offset_scores to authenticated;
