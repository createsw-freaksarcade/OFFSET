-- Enforce unique nicknames atomically for all clients.
create unique index if not exists offset_profiles_nickname_unique
on public.offset_profiles (lower(btrim(nickname)));
