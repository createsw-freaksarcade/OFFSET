-- Preserve all existing records while adding the mode of the best play.
alter table public.offset_scores add column if not exists modes text not null default '';
