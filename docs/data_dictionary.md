# Dicionário de dados — Fuel Intelligence (banco `fuel_intel`)

Classificação de cada fonte: **Real** (como publicada), **Derivado** (calculado por nós de dado real), **Estimado**, **Simulado**.
Nada neste banco é Simulado. Referência: `sql/ddl/*.sql`.

## Schema `core`

### `dim_municipio` — Real (IBGE)
5.571 linhas (5.569 municípios + DF + Fernando de Noronha).
| Coluna | Tipo | Descrição |
|---|---|---|
| cod_ibge (PK) | CHAR(7) | Código IBGE de 7 dígitos |
| nome, uf, regiao | texto | Nome oficial, sigla da UF, sigla da região |

### `dim_produto` — Derivado
| Coluna | Descrição |
|---|---|
| produto (PK) | GASOLINA_C, GASOLINA_C_ADITIVADA, ETANOL_HIDRATADO, DIESEL_S500, DIESEL_S10, GNV, GLP_P13 |
| unidade | R$/L, R$/m3 (GNV) ou R$/13kg (GLP). **Nunca misturar unidades em médias.** |
| grupo | GASOLINA, ETANOL, DIESEL, GNV, GLP |

### `dim_posto` — Real (ANP, levantamento de preços)
44.526 CNPJs que aparecem na pesquisa de preços (inclui revendedores de GLP, que têm CNPJ próprio).
Colunas: cnpj (PK, 14 dígitos), revenda, cod_ibge, bairro, cep, bandeira, primeira_coleta, ultima_coleta.
Limitação: a ANP pesquisa uma amostra de ~459 municípios por semana, não todos.

### `fato_preco` — Real (ANP) + colunas Derivadas
8.206.474 linhas: uma por posto, produto e data de coleta.
| Coluna | Descrição |
|---|---|
| valor_venda | Preço ao consumidor na unidade do produto (`valor_compra` vem vazio na ANP e foi descartado: **não há análise de margem**) |
| data_coleta | Data da coleta (Real) |
| semana | Segunda-feira da semana da coleta (**Derivado**) |
| preco_implausivel | Marca preços fora de faixa ampla; hoje 0 linhas. A detecção de anomalias será estatística (Etapa 4) |
| arquivo_origem | Arquivo da ANP de onde a linha veio (rastreabilidade) |

### `cadastro_posto` — Real (ANP, cadastro de revendedores)
45.906 postos autorizados. cod_ibge casado por UF + nome normalizado, com de-para manual em `data/reference/depara_municipios.csv`. A bandeira do cadastro usa nomes diferentes dos da pesquisa de preços (ex.: "BANDEIRA BRANCA" x "BRANCA"): padronizar antes de cruzar.

### `fato_venda_municipio` — Real (ANP), com tratamento nosso
Vendas anuais por município e produto. Unidades: litros (gasolina C, etanol hidratado, diesel) e kg (GLP_P13, GLP_OUTROS). Chave: (ano, cod_ibge, produto). ~784 mil linhas, 1990–2024.
Tratamentos documentados:
- A ANP publicou o bloco de 1990–91 duplicado nos arquivos: 23.312 cópias exatas removidas.
- Até 1999 os códigos IBGE do arquivo diferem dos atuais: o código só é aceito se UF e nome batem; senão usa-se UF + nome. Resolvidas por UF+nome: ~125 mil linhas.
- Não carregadas (limitação declarada, ~0,15%): 661 ambíguas, 540 não resolvidas (maioria em 1992–99) e 448 em colisão de chave, descartadas em vez de somadas.
- 43 valores **negativos**, todos de GLP (P13 ou OUTROS) em 2023–24, de -1 kg a -17.276 kg. Mantidos como a ANP publicou; provavelmente ajustes (interpretação nossa, não confirmada). Excluir ou zerar nas somas de GLP por município; não afetam os combustíveis líquidos.
- **A venda é registrada no município da ANP, não necessariamente onde o combustível é consumido.** Exemplo: Tabocão (TO), 3.804 habitantes, tem 29–92 milhões de L de diesel por ano. Tratar como outlier e excluir de rankings por habitante.

### `fato_venda_uf_mes` — Real (ANP)
Vendas mensais por UF, produto, em m³ (95.472 linhas, até 2026; **2026 é ano parcial**).

### `populacao` — Real (IBGE, SIDRA tabela 6579 + Censo)
(cod_ibge, ano, populacao). Não há 2022 e 2023 nas estimativas; há quebra de base entre 2021 e 2024 (Censo) — interpretação nossa, não confirmada pelo IBGE.

### `pib_municipal` — Real (IBGE, SIDRA tabela 5938)
PIB a preços correntes, em mil reais, até 2023.

### `serie_bcb` — Real (Banco Central, SGS)
Séries 1 (dólar), 433 (IPCA), 432 (Selic meta). (serie, data, valor).

### `icms_ad_rem` — Real (CONFAZ), digitado manualmente
12 linhas: valor em R$/L (GLP em R$/kg), início de vigência, norma, fonte. Pendências: confirmar o início de 2026 (jan ou fev) e os valores de GLP 2023–2025; ICMS percentual anterior a 2023 não está carregado.

## Schema `marts` (views analíticas)
- `preco_semanal_uf`: preço médio, mediana, mín., máx. e nº de postos por semana, UF e produto. Sempre ler junto com `n_postos`: UFs como RR e AC têm 4 a 9 postos.
- `mercado_municipio`: população, PIB, postos, litros, postos por 100 mil habitantes, litros por posto/mês, `tem_pesquisa_precos`.

## Regras gerais
- CNPJ sempre com 14 dígitos; CEP com 8; códigos IBGE com 7, como texto.
- `valor_compra` indisponível: sem análise de margem.
- OpenStreetMap (28.614 postos, ~62% do cadastro ANP) é só camada visual; a contagem de postos vem da ANP.
