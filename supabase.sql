-- 업무 캘린더 동기화용 Supabase 설정
-- Supabase 대시보드 → SQL Editor → 이 파일 내용을 붙여 넣고 Run.
--
-- 서버에는 [저장소 ID(키에서 유도한 해시), 암호문, 버전]만 저장된다.
-- 테이블은 직접 읽거나 목록을 볼 수 없게 막고, 아래 두 함수로만 접근한다.
-- 저장소 ID를 모르면 남의 데이터를 읽거나 덮어쓸 수 없다.

create table if not exists public.vaults (
  vid        text primary key check (vid ~ '^[0-9a-f]{64}$'),
  data       text not null check (length(data) <= 5000000),
  rev        bigint not null default 1,
  updated_at timestamptz not null default now()
);

alter table public.vaults enable row level security;   -- 정책을 만들지 않으므로 직접 접근은 전부 거부
revoke all on public.vaults from anon, authenticated;

create or replace function public.get_vault(p_vid text)
returns json
language sql
security definer
set search_path = public
as $$
  select json_build_object('data', data, 'rev', rev) from public.vaults where vid = p_vid;
$$;

-- p_rev: 마지막으로 받은 버전(없으면 0). 그 사이 다른 기기가 저장했으면 ok=false를 돌려주고, 앱이 다시 받아 병합한다.
create or replace function public.put_vault(p_vid text, p_data text, p_rev bigint)
returns json
language plpgsql
security definer
set search_path = public
as $$
declare
  cur bigint;
begin
  select rev into cur from public.vaults where vid = p_vid for update;
  if cur is null then
    if p_rev <> 0 then
      return json_build_object('ok', false, 'rev', 0);
    end if;
    insert into public.vaults (vid, data) values (p_vid, p_data)
      on conflict (vid) do nothing;
    if not found then
      return json_build_object('ok', false, 'rev', 1);
    end if;
    return json_build_object('ok', true, 'rev', 1);
  end if;
  if cur <> p_rev then
    return json_build_object('ok', false, 'rev', cur);
  end if;
  update public.vaults set data = p_data, rev = rev + 1, updated_at = now() where vid = p_vid;
  return json_build_object('ok', true, 'rev', cur + 1);
end;
$$;

revoke all on function public.get_vault(text) from public;
revoke all on function public.put_vault(text, text, bigint) from public;
grant execute on function public.get_vault(text) to anon;
grant execute on function public.put_vault(text, text, bigint) to anon;

-- ─────────────────────────────────────────────────────────────
-- 메모 사진 (v2.20~). 사진마다 따로 암호화해서 한 번만 올린다.
-- 위 vaults(1분마다 올라가는 일정·메모 묶음)와 분리돼서 동기화가 무거워지지 않는다.
-- 이미 위 내용을 실행했어도 이 파일 전체를 다시 Run 해도 안전하다.
create table if not exists public.blobs (
  vid        text not null check (vid ~ '^[0-9a-f]{64}$'),
  bid        text not null check (bid ~ '^[a-z0-9]{6,40}$'),
  data       text not null check (length(data) <= 8000000),
  created_at timestamptz not null default now(),
  primary key (vid, bid)
);

alter table public.blobs enable row level security;
revoke all on public.blobs from anon, authenticated;

create or replace function public.get_blob(p_vid text, p_bid text)
returns json
language sql
security definer
set search_path = public
as $$
  select json_build_object('data', data) from public.blobs where vid = p_vid and bid = p_bid;
$$;

create or replace function public.put_blob(p_vid text, p_bid text, p_data text)
returns json
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.blobs (vid, bid, data) values (p_vid, p_bid, p_data)
    on conflict (vid, bid) do nothing;
  return json_build_object('ok', true);
end;
$$;

revoke all on function public.get_blob(text, text) from public;
revoke all on function public.put_blob(text, text, text) from public;
grant execute on function public.get_blob(text, text) to anon;
grant execute on function public.put_blob(text, text, text) to anon;

-- 사진 정리·사용량 (v2.21) ------------------------------------------------
create or replace function public.blob_usage(p_vid text)
returns json
language sql
security definer
set search_path = public
as $$
  select json_build_object('n', count(*), 'bytes', coalesce(sum(octet_length(data)), 0))
    from public.blobs where vid = p_vid;
$$;

create or replace function public.list_blobs(p_vid text)
returns json
language sql
security definer
set search_path = public
as $$
  select coalesce(json_agg(json_build_object('bid', bid, 'at', created_at)), '[]'::json)
    from public.blobs where vid = p_vid;
$$;

-- 하루 안에 올라온 사진은 다른 기기에서 아직 메모가 안 올라왔을 수 있어서 지우지 않음
create or replace function public.delete_blobs(p_vid text, p_bids text[])
returns json
language plpgsql
security definer
set search_path = public
as $$
declare n int;
begin
  delete from public.blobs
    where vid = p_vid and bid = any(p_bids) and created_at < now() - interval '1 day';
  get diagnostics n = row_count;
  return json_build_object('deleted', n);
end;
$$;

revoke all on function public.blob_usage(text) from public;
revoke all on function public.list_blobs(text) from public;
revoke all on function public.delete_blobs(text, text[]) from public;
grant execute on function public.blob_usage(text) to anon;
grant execute on function public.list_blobs(text) to anon;
grant execute on function public.delete_blobs(text, text[]) to anon;
