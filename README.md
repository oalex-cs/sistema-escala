# Sistema de Escala

Aplicacao web para cadastrar membros, coletar disponibilidades mensais e gerar escalas de culto.

## Fundacao atual

- Flask com entrada serverless em `api/index.py`.
- Configuracao por variaveis de ambiente.
- Cliente Supabase server-side via REST.
- Endpoint publico de diagnostico em `/api/health`.
- Login administrativo por senha unica em `/login`.
- Area administrativa protegida em `/admin`.
- Cadastro de membros com WhatsApp unico.
- Campanhas mensais com sabados calculados automaticamente.
- Edicao dos sabados que terao culto em cada campanha.
- Formulario publico de disponibilidade em `/membro`.
- Geracao e persistencia de escala por campanha.
- Exportacao CSV e JPEG da escala salva.
- Schema inicial em `migrations/001_initial_schema.sql`.

## Variaveis de ambiente

Copie `.env.example` para `.env` no desenvolvimento local e preencha:

```txt
ADMIN_PASSWORD=
SECRET_KEY=
SUPABASE_URL=
SUPABASE_KEY=
APP_ENV=development
```

Em producao, configure as mesmas variaveis no Vercel.

## Banco de dados

1. Crie um projeto no Supabase.
2. Abra o SQL Editor.
3. Rode o conteudo de `migrations/001_initial_schema.sql`.
4. Configure `SUPABASE_URL` e `SUPABASE_KEY`.
5. Acesse `/api/health` para validar a conexao e as tabelas.

O endpoint `/api/health` retorna `200` quando o sistema esta pronto e `503` quando falta alguma configuracao obrigatoria. Em producao ele precisa retornar `"ok": true`.

## Execucao local

```bash
python -m venv .venv
pip install -r requirements.txt
python run.py
```

Depois acesse `http://localhost:5000`.

## Testes

```bash
python -m unittest discover -s tests -p "test*.py"
```

A suite cobre os pontos minimos de prontidao para producao: health check, bloqueio de fallback local em producao e CSRF nas acoes administrativas.

## Autenticacao administrativa

- `GET /login` exibe o formulario de acesso.
- `POST /login` valida a senha em `ADMIN_PASSWORD`.
- `POST /logout` encerra a sessao.
- Rotas protegidas redirecionam para `/login`.
- APIs protegidas retornam JSON com status `401`.

## Cadastro de membros

- `GET /api/membros` lista membros.
- `POST /api/membros` cria membro com `nome` e `whatsapp`.
- `PUT /api/membros/<id>` atualiza dados ou status `ativo`.
- `DELETE /api/membros/<id>` remove membro.
- O backend normaliza `nome_key` e `whatsapp_key`.
- Em desenvolvimento sem Supabase, o app usa `LOCAL_DATA_DIR` como fallback local.

## Campanhas mensais

- `GET /api/campanhas` lista campanhas.
- `POST /api/campanhas` cria campanha pelo campo `mes`, no formato `AAAA-MM`.
- `POST /api/campanhas/<id>/ativar` reabre uma campanha anterior.
- `PUT /api/campanhas/<id>/sabados` salva quais sabados terao culto.
- Apenas uma campanha fica ativa por vez.
- Os sabados do mes sao calculados automaticamente.

## Formulario publico

- `GET /membro` exibe o formulario publico.
- `GET /api/public/campanha` retorna a campanha ativa.
- `POST /api/public/disponibilidade` cria o membro se necessario e substitui as disponibilidades dele na campanha ativa.

## Disponibilidades

- `GET /api/campanhas/<id>/disponibilidades` lista respostas agrupadas por sabado e por membro.
- `POST /api/campanhas/<id>/zerar-respostas` remove apenas as disponibilidades da campanha selecionada.

## Geracao de escala

- `POST /api/campanhas/<id>/gerar-escala` gera e salva a escala da campanha.
- `GET /api/campanhas/<id>/escala` retorna a escala salva.
- `PUT /api/campanhas/<id>/escala` salva edicoes manuais da escala.
- `GET /api/campanhas/<id>/exportar-csv` exporta a escala salva em CSV.
- O algoritmo seleciona ate 2 membros por sabado.
- A prioridade e: quem serviu menos vezes, quem tem menos oportunidades no mes, quem ficou mais tempo sem servir e ordem alfabetica.
- A regra de evitar sabados consecutivos so e relaxada quando faltam opcoes.

## Exportacao

- O CSV usa a escala salva da campanha selecionada.
- Cada sabado exporta uma linha por vaga, mesmo quando a vaga esta vazia.
- O separador usado e ponto e virgula para facilitar abertura em planilhas em pt-BR.
- O JPEG e gerado no navegador a partir da escala carregada no painel admin.

## Checklist de producao

1. Subir a branch final para o repositorio conectado ao Vercel.
2. Criar o projeto no Supabase.
3. Executar `migrations/001_initial_schema.sql` no SQL Editor do Supabase.
4. Configurar no Vercel:
   - `ADMIN_PASSWORD`
   - `SECRET_KEY`
   - `SUPABASE_URL`
   - `SUPABASE_KEY`
   - `APP_ENV=production`
5. Fazer redeploy depois de alterar variaveis de ambiente.
6. Abrir `/api/health` no dominio de producao e confirmar `"ok": true`.
7. Testar login admin, criacao de campanha, cadastro de membro, formulario publico, geracao da escala e exportacoes.

Em `APP_ENV=production`, o sistema nao usa arquivos locais como fallback de persistencia. Se Supabase estiver ausente ou inacessivel, as rotas retornam erro `503` em vez de gravar dados no disco do deploy.

## Seguranca aplicada

- Cookies de sessao `HttpOnly`, `SameSite=Lax` e `Secure` em producao.
- Sessao administrativa permanente limitada a 12 horas.
- Token CSRF em login, logout e rotas administrativas mutaveis.
- Headers de seguranca basicos: CSP, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy` e `Permissions-Policy`.
- Limite de payload de 1 MB para reduzir abuso de requisicoes.
