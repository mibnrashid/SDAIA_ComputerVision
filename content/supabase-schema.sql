-- Supabase schema for the SDAIA course sites (project: sdaia-courses).
-- Students can only INSERT. Nobody can read rows through the public key
-- except through get_results(), which needs the instructor password.
-- Run once in the Supabase SQL editor. Safe to re-run.

create extension if not exists pgcrypto with schema extensions;

create table if not exists public.submissions (
  id          uuid primary key,
  course      text not null check (char_length(course) <= 40),
  cohort      text not null check (char_length(cohort) <= 40),
  kind        text not null check (kind in ('pretest','posttest','exam','project-team','activity')),
  item        text check (char_length(item) <= 60),          -- activity id
  name        text check (char_length(name) <= 120),
  team        text check (char_length(team) <= 120),
  score       int,
  max         int,
  answers     text check (char_length(answers) <= 200),       -- e.g. "ACB-D..."
  payload     jsonb check (pg_column_size(payload) <= 8000),
  device      text check (char_length(device) <= 60),
  client_at   timestamptz,
  created_at  timestamptz not null default now()
);

create index if not exists submissions_course_cohort on public.submissions (course, cohort, kind);

alter table public.submissions enable row level security;

revoke all on public.submissions from anon, authenticated;
grant insert on public.submissions to anon, authenticated;

drop policy if exists "students insert" on public.submissions;
create policy "students insert" on public.submissions
  for insert to anon, authenticated with check (true);

-- Instructor password, stored as a bcrypt hash only. The repo is public:
-- replace CHANGE-ME in the SQL editor, never commit the real password.
create table if not exists public.instructor_secret (
  id int primary key default 1 check (id = 1),
  pass_hash text not null
);
alter table public.instructor_secret enable row level security;
revoke all on public.instructor_secret from anon, authenticated;

insert into public.instructor_secret (id, pass_hash)
values (1, extensions.crypt('CHANGE-ME', extensions.gen_salt('bf')))
on conflict (id) do update set pass_hash = excluded.pass_hash;

-- Results for the results page. Wrong password -> error, no rows.
create or replace function public.get_results(pass text, p_course text, p_cohort text)
returns setof public.submissions
language plpgsql
security definer
set search_path = public, extensions
as $$
begin
  if not exists (select 1 from public.instructor_secret s
                 where s.pass_hash = extensions.crypt(pass, s.pass_hash)) then
    perform pg_sleep(1);
    raise exception 'wrong password';
  end if;
  return query
    select * from public.submissions
    where course = p_course and (p_cohort = '' or cohort = p_cohort)
    order by created_at;
end;
$$;

revoke all on function public.get_results(text, text, text) from public;
grant execute on function public.get_results(text, text, text) to anon, authenticated;
