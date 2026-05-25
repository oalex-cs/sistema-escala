# Requisitos para reconstruir o projeto Escala de Culto

## Objetivo

Construir uma aplicacao web para cadastrar membros, coletar disponibilidades mensais e gerar escalas de culto, mantendo o deploy simples, estavel e sem dependencia de arquivos locais em producao.

## Decisoes de escopo para evitar problemas no deploy

1. Supabase sera obrigatorio em producao.
   - Nao usar `membros.json`, SQLite local ou escrita em arquivo no Vercel.
   - O JSON pode existir apenas como fallback local de desenvolvimento.

2. A aplicacao deve ser stateless.
   - Nenhum dado critico pode ficar em memoria.
   - Nenhum dado critico pode ser escrito no filesystem do servidor.

3. O deploy principal deve sair da branch `main`.
   - Evitar depender de branches de preview para producao.
   - Toda correcao aprovada deve chegar na `main` antes do redeploy.

4. Excel deve ser opcional no MVP.
   - CSV e suficiente para primeira versao.
   - XLSX pode ser mantido, mas sem `pandas` se possivel, usando `openpyxl` direto para reduzir peso do deploy.

5. WhatsApp sera identificador unico do membro.
   - O nome e apenas exibicao.
   - O sistema normaliza telefone para evitar duplicidade.

6. Disponibilidade sera por campanha.
   - Nao salvar disponibilidade como lista dentro do membro.
   - Isso evita limpeza manual complexa e duplicidade entre meses.

## Funcionalidades do MVP

### Acesso administrativo

- Login administrativo por senha unica em `ADMIN_PASSWORD`.
- Sessao por cookie assinado com `SECRET_KEY`.
- Logout.
- Bloqueio das rotas administrativas e APIs privadas.

### Cadastro de membros

- Criar membro com:
  - nome completo
  - WhatsApp com DDD
- Normalizar nome em `nome_key`.
- Normalizar WhatsApp em `whatsapp_key`.
- Impedir dois membros com o mesmo `whatsapp_key`.
- Listar membros.
- Remover ou desativar membro.
- Exibir telefone formatado para diferenciar homonimos.

### Campanhas mensais

- Criar/ativar campanha por mes, exemplo `2026-06`.
- Calcular sabados do mes automaticamente.
- Manter apenas uma campanha ativa.
- Listar historico de campanhas.
- Reabrir campanha anterior.

### Formulario publico

- Rota publica `/membro`.
- Buscar campanha ativa.
- Pedir:
  - nome completo
  - WhatsApp
  - sabados disponiveis
- Ao enviar:
  - localizar membro por `whatsapp_key`
  - criar membro se nao existir
  - substituir disponibilidades daquele membro naquela campanha
- Nao exigir login para membros.

### Disponibilidades

- Disponibilidades vinculadas a:
  - membro
  - campanha
  - data
- Uma mesma pessoa nao pode enviar a mesma data duas vezes.
- Zerar respostas da campanha deve apagar apenas disponibilidades daquela campanha.

### Geracao de escala

- Gerar escala para a campanha ativa.
- Regras iniciais:
  - selecionar ate 2 membros por sabado
  - evitar que o mesmo membro sirva em sabados consecutivos
  - priorizar quem serviu menos vezes na campanha
- Permitir salvar a escala gerada.
- Permitir editar manualmente os membros de cada data.

### Exportacao

- CSV no MVP.
- XLSX opcional.
- Exportar somente a escala aberta.

### Diagnostico

- Endpoint publico seguro `/api/health`.
- Deve retornar:
  - app online
  - Supabase configurado
  - tabelas acessiveis
  - admin configurado
- Logs de excecao devem imprimir traceback no runtime do deploy.

## Fora do escopo inicial

- Envio automatico de WhatsApp.
- Multiusuario com permissoes diferentes.
- Recuperacao de senha.
- App mobile nativo.
- PDF.
- Notificacoes/agendamentos automaticos.
- Realtime.
- Upload de arquivos.

Essas features podem entrar depois que o deploy e persistencia estiverem estabilizados.

## Arquitetura recomendada

### Frontend

- HTML templates ou frontend simples.
- CSS minimalista e responsivo.
- JavaScript sem dependencia pesada.
- Nenhum dado sensivel no cliente.

### Backend

- Flask ou FastAPI.
- Rotas serverless compatíveis com Vercel.
- Sem estado local.
- Sem escrita em arquivo em producao.
- APIs retornando JSON padronizado.

### Banco de dados

Supabase Postgres.

Tabelas recomendadas:

```sql
create extension if not exists "pgcrypto";

create table membros (
  id uuid primary key default gen_random_uuid(),
  nome text not null,
  nome_key text not null,
  whatsapp text not null,
  whatsapp_key text not null unique,
  ativo boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table campanhas (
  id text primary key,
  ano integer not null,
  mes integer not null,
  nome text not null,
  sabados jsonb not null default '[]'::jsonb,
  ativa boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index campanhas_apenas_uma_ativa
on campanhas (ativa)
where ativa = true;

create table disponibilidades (
  id uuid primary key default gen_random_uuid(),
  membro_id uuid not null references membros(id) on delete cascade,
  campanha_id text not null references campanhas(id) on delete cascade,
  data date not null,
  created_at timestamptz not null default now(),
  unique (membro_id, campanha_id, data)
);

create table escalas (
  id uuid primary key default gen_random_uuid(),
  campanha_id text not null references campanhas(id) on delete cascade,
  itens jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (campanha_id)
);
```

## APIs recomendadas

### Publicas

- `GET /api/health`
- `GET /api/public/campanha`
- `POST /api/public/disponibilidade`

### Admin

- `POST /login`
- `POST /logout`
- `GET /api/membros`
- `POST /api/membros`
- `PUT /api/membros/:id`
- `DELETE /api/membros/:id`
- `GET /api/campanhas`
- `POST /api/campanhas`
- `POST /api/campanhas/:id/ativar`
- `POST /api/campanhas/:id/zerar-respostas`
- `GET /api/campanhas/:id/disponibilidades`
- `POST /api/campanhas/:id/gerar-escala`
- `GET /api/campanhas/:id/escala`
- `PUT /api/campanhas/:id/escala`
- `GET /api/campanhas/:id/exportar-csv`

## Variaveis de ambiente

Obrigatorias em producao:

```txt
ADMIN_PASSWORD=
SECRET_KEY=
SUPABASE_URL=
SUPABASE_KEY=
```

Recomendacoes:

- `SECRET_KEY` deve ser longa e aleatoria.
- `SUPABASE_KEY` pode ser service role se as APIs forem todas server-side.
- Nunca expor service role no frontend.

## Checklist de deploy

1. Criar projeto Supabase.
2. Rodar schema SQL.
3. Configurar env vars no Vercel.
4. Garantir deploy da branch `main`.
5. Redeploy apos alterar env vars.
6. Testar `/api/health`.
7. Testar login.
8. Criar campanha do mes.
9. Enviar disponibilidade pelo formulario publico.
10. Gerar escala.
11. Editar escala.
12. Exportar CSV.

## Criterios de aceite

- O app nao grava arquivos em producao.
- `/api/health` retorna `ok: true`.
- Login admin funciona apos redeploy.
- Membro com mesmo WhatsApp nao duplica.
- Campanhas antigas continuam acessiveis.
- Zerar respostas remove apenas dados da campanha selecionada.
- Escala gerada fica salva no banco.
- Deploy novo nao exige ajuste manual fora de env vars e migrations.

