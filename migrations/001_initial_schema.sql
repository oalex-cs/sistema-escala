create extension if not exists "pgcrypto";

create or replace function set_updated_at()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

create table if not exists membros (
  id uuid primary key default gen_random_uuid(),
  nome text not null,
  nome_key text not null,
  whatsapp text not null,
  whatsapp_key text not null unique,
  ativo boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists campanhas (
  id text primary key,
  ano integer not null,
  mes integer not null,
  nome text not null,
  sabados jsonb not null default '[]'::jsonb,
  ativa boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists campanhas_apenas_uma_ativa
on campanhas (ativa)
where ativa = true;

create table if not exists disponibilidades (
  id uuid primary key default gen_random_uuid(),
  membro_id uuid not null references membros(id) on delete cascade,
  campanha_id text not null references campanhas(id) on delete cascade,
  data date not null,
  created_at timestamptz not null default now(),
  unique (membro_id, campanha_id, data)
);

create table if not exists escalas (
  id uuid primary key default gen_random_uuid(),
  campanha_id text not null references campanhas(id) on delete cascade,
  itens jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (campanha_id)
);

drop trigger if exists set_membros_updated_at on membros;
create trigger set_membros_updated_at
before update on membros
for each row execute function set_updated_at();

drop trigger if exists set_campanhas_updated_at on campanhas;
create trigger set_campanhas_updated_at
before update on campanhas
for each row execute function set_updated_at();

drop trigger if exists set_escalas_updated_at on escalas;
create trigger set_escalas_updated_at
before update on escalas
for each row execute function set_updated_at();
