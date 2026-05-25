# Design System Extraido

Referencia: `C:\Users\USER\Downloads\Dropship - Discover Winning Products To Sell.html`

## Identidade

- Produto SaaS moderno, limpo e luminoso.
- Direcao visual baseada em azul vivo, superficies brancas/azuladas e cards flutuantes.
- Interface com alta sensacao de leveza: sombras macias, bordas arredondadas e bastante respiro.

## Tokens Aplicados

- Azul principal: `#225aea`
- Azul escuro: `#1448cb`
- Azul profundo: `#072f94`
- Azul claro: `#94b2ff`
- Fundo suave: `#f9fbff`
- Linhas: `#d9e2ff` e `#c5cce3`
- Texto principal: `#1f1f1f`
- Texto secundario: `#758696`
- Sucesso: `#16895a`
- Erro: `#d71313`

## Tipografia

- Fonte principal: `Inter`, com fallback para `Arial`, `sans-serif`.
- Uso: headings, corpo, controles, tabelas e exportacoes devem permanecer na familia Inter.
- Peso visual predominante: `600` e `700`.
- Letter spacing mantido em `0` no projeto para preservar legibilidade.

## Componentes

- Botao primario em pill com gradiente azul no hover.
- Botoes secundarios brancos com borda azulada e sombra leve.
- Cards com raio entre `18px` e `28px`.
- Inputs com borda azulada, foco em glow azul e cantos arredondados.
- Tabelas dentro de containers arredondados com hover suave por linha.
- Badges/status em formato pill.

## Animacoes

- Curva principal: `cubic-bezier(.34, 1.56, .64, 1)`.
- Entrada de paineis: fade + `translateY(14px)` + leve scale.
- Hover de cards/botoes: `translateY(-1px/-2px)` e aumento de sombra.
- Respeita `prefers-reduced-motion`.
