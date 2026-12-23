# Guia do Power BI — Fuel Intelligence

Este guia monta, passo a passo, o relatório `fuel_intelligence.pbix` sobre os **mesmos Parquets do painel Streamlit** (`app/data/`).
Por isso os números do Power BI devem bater com os do painel — essa é a principal validação (seção 7).

> **Aviso de honestidade:** as medidas DAX abaixo foram escritas e revisadas por mim, mas **não foram executadas em um Power BI real**
> (só existe Power BI Desktop em Windows). Se alguma medida der erro ou número diferente do painel, a seção 7 diz como localizar
> a diferença. Mande a mensagem de erro exata e eu corrijo.

---

## 0. O que o Power BI acrescenta (e o que NÃO deve duplicar)

| Streamlit (já pronto) | Power BI (este guia) |
|---|---|
| Exploração, filtros livres, previsão, segmentação | Relatório executivo de leitura rápida, com identidade visual e navegação por páginas |
| Roda online (Streamlit Cloud) | Arquivo `.pbix` + PDF + prints para o portfólio |

Regras herdadas do projeto (valem aqui também):
1. **Nunca misturar unidades** num mesmo gráfico ou média (R$/L, R$/m³ do GNV e R$/botijão do GLP).
2. **Semana de cobertura insuficiente = buraco na linha**, nunca valor inventado.
3. Todo visual declara a fonte e o tipo do dado (**Real / Derivado / Estimado**).
4. Correlação com o ICMS é **descritiva**: o estudo de "repasse" foi inconclusivo e o relatório não afirma causa.

---

## 1. Preparação (no terminal, na raiz do projeto)

```powershell
python scripts/27_exportar_dados_app.py      # gera/atualiza app/data/*.parquet e malha.geojson
python scripts/28_exportar_centroides.py     # NOVO: gera app/data/municipios_centroides.parquet (lat/lon por município)
```

Por que o `28`? O Power BI não lê GeoJSON direto (o "mapa de formas" pede TopoJSON) e geocodificar municípios pelo nome erra
em homônimos (há várias "Santa Luzia"). Um ponto por município, pelo código IBGE, é exato.

Confira que existem em `app/data/`: `preco_semanal_uf`, `preco_nacional_semanal`, `consumo_uf_mensal`, `populacao_uf_ano`,
`consumo_municipio_ultimo_ano`, `mercado_municipio`, `segmentos_municipios`, `segmentos_perfil`, `previsao_12_semanas`,
`previsao_metricas`, `alertas_preco_agregado`, `alertas_vendas_municipio`, `icms_ad_rem`, `municipios_centroides`.
(`malha.geojson` **não** é usado no Power BI.)

---

## 2. Conectar aos dados

### 2.1 Parâmetro com a pasta (para o arquivo funcionar em qualquer máquina)
1. Power BI Desktop → **Transformar dados** (Power Query).
2. **Gerenciar parâmetros → Novo parâmetro**: nome `PastaDados`, tipo *Texto*, valor atual `C:\projetos\fuel-intelligence\app\data\`
   (com a barra final).

### 2.2 Importar cada Parque't
Para cada arquivo da lista da seção 1 (exceto `malha.geojson`):
1. **Nova origem → Consulta em branco → Editor avançado** e cole (trocando `NOME`):

```m
let
    Fonte = Parquet.Document(File.Contents(PastaDados & "NOME.parquet"))
in
    Fonte
```
2. Renomeie a consulta para `NOME` (sem `.parquet`).

### 2.3 Tipos de dados (importante — é onde os relacionamentos quebram)
Ainda no Power Query:
- Em **todas** as tabelas que têm `cod_ibge`: tipo **Texto**.
- `semana`, `ano_mes`, `vigencia_inicio`: tipo **Data** (não Data/Hora).
- Colunas de preço, volume, `valor`, `previsto`, `inferior`, `superior`: **Número decimal**.
- `ano`, `mes`, `n_postos`, `populacao`: **Número inteiro**.

Parquet grava a semana de cobertura insuficiente como **vazio (null)** na coluna `preco` — é isso que cria o buraco na linha.
Confira: filtre `preco_nacional_semanal` por `cobertura_ok = false`; a coluna `preco` deve estar vazia nessas linhas.

**Fechar e aplicar.**

---

## 3. Modelo de dados

### 3.1 Tabelas de apoio (Modelagem → Nova tabela; cole o DAX)

**Calendário** (depois: *Ferramentas de tabela → Marcar como tabela de datas*, coluna `Data`):
```dax
dCalendario =
ADDCOLUMNS(
    SELECTCOLUMNS(CALENDAR(DATE(1990, 1, 1), DATE(2027, 12, 31)), "Data", [Date]),
    "Ano", YEAR([Data]),
    "Mes", MONTH([Data]),
    "AnoMes", FORMAT([Data], "yyyy-mm"),
    "MesNome", FORMAT([Data], "mmm")
)
```
Depois: selecione `MesNome` → *Classificar por coluna* → `Mes`.

**Produtos de preço** (nome amigável, unidade e ordem — a unidade é a trava contra misturar produtos):
```dax
dProdutoPreco =
DATATABLE(
    "produto", STRING, "nome", STRING, "unidade", STRING, "ordem", INTEGER,
    {
        {"GASOLINA_C",           "Gasolina comum (C)",     "R$/L",        1},
        {"GASOLINA_C_ADITIVADA", "Gasolina C aditivada",   "R$/L",        2},
        {"ETANOL_HIDRATADO",     "Etanol hidratado",       "R$/L",        3},
        {"DIESEL_S10",           "Diesel S10",             "R$/L",        4},
        {"DIESEL_S500",          "Diesel S500",            "R$/L",        5},
        {"GNV",                  "GNV",                    "R$/m³",       6},
        {"GLP_P13",              "GLP (botijão de 13 kg)", "R$/botijão",  7}
    }
)
```
(Classifique `nome` por `ordem`.)

**UFs:**
```dax
dUF =
DISTINCT(SELECTCOLUMNS(mercado_municipio, "uf", mercado_municipio[uf], "regiao", mercado_municipio[regiao]))
```

**Coluna calculada** em `consumo_uf_mensal` (para ligar ao calendário):
```dax
Data = DATE(consumo_uf_mensal[ano], consumo_uf_mensal[mes], 1)
```

**Tabela de medidas:** *Página inicial → Inserir dados*, nomeie `_Medidas`, apague a coluna vazia e carregue. Todas as medidas abaixo ficam nela.

### 3.2 Relacionamentos (Exibição de modelo; sempre "um para muitos", filtro em uma direção)

| De (lado 1) | Para (lado muitos) |
|---|---|
| `dCalendario[Data]` | `preco_semanal_uf[semana]`, `preco_nacional_semanal[semana]`, `previsao_12_semanas[semana]`, `consumo_uf_mensal[Data]`, `alertas_preco_agregado[ano_mes]` |
| `dProdutoPreco[produto]` | `preco_semanal_uf[produto]`, `preco_nacional_semanal[produto]`, `previsao_12_semanas[produto]`, `alertas_preco_agregado[produto]` |
| `dUF[uf]` | `preco_semanal_uf[uf]`, `consumo_uf_mensal[uf]`, `populacao_uf_ano[uf]`, `alertas_preco_agregado[uf]`, `mercado_municipio[uf]` |
| `mercado_municipio[cod_ibge]` | `consumo_municipio_ultimo_ano[cod_ibge]`, `alertas_vendas_municipio[cod_ibge]`, `segmentos_municipios[cod_ibge]` (1:1), `municipios_centroides[cod_ibge]` (1:1) |

Tabelas **sem** relacionamento (de propósito): `icms_ad_rem`, `segmentos_perfil`, `previsao_metricas`.

Por que não há dimensão de produto para o consumo? Os nomes de produto das vendas (ANP) são outros textos
("ETANOL HIDRATADO", "ÓLEO DIESEL"…) que os da pesquisa de preços (`ETANOL_HIDRATADO`, `DIESEL_S10`…), e **são coisas diferentes**
(diesel vendido ≠ diesel S10 pesquisado). Forçar uma ligação criaria equivalências que a fonte não afirma. O consumo usa a coluna
`produto` da própria tabela.

---

## 4. Medidas DAX

Crie cada uma em *Nova medida*, com a tabela `_Medidas` selecionada.

### 4.1 Preços
```dax
-- Só calcula com UM produto selecionado: impede média misturando unidades.
Preço nacional (R$) =
IF(
    HASONEVALUE(dProdutoPreco[produto]),
    AVERAGE(preco_nacional_semanal[preco])      -- semanas sem cobertura têm preço vazio e são ignoradas
)

Última semana com dado =
CALCULATE(
    MAX(preco_nacional_semanal[semana]),
    FILTER(preco_nacional_semanal, NOT ISBLANK(preco_nacional_semanal[preco]))
)

Preço atual (R$) =
VAR ultima = [Última semana com dado]
RETURN CALCULATE([Preço nacional (R$)], REMOVEFILTERS(dCalendario), preco_nacional_semanal[semana] = ultima)

-- Janelas fixas em 28 e 364 dias antes da última semana COM dado. Se a semana-base tiver cobertura baixa, fica vazio.
Variação 4 semanas (%) =
VAR ultima = [Última semana com dado]
VAR atual  = CALCULATE([Preço nacional (R$)], REMOVEFILTERS(dCalendario), preco_nacional_semanal[semana] = ultima)
VAR antes  = CALCULATE([Preço nacional (R$)], REMOVEFILTERS(dCalendario), preco_nacional_semanal[semana] = ultima - 28)
RETURN DIVIDE(atual - antes, antes)

Variação 52 semanas (%) =
VAR ultima = [Última semana com dado]
VAR atual  = CALCULATE([Preço nacional (R$)], REMOVEFILTERS(dCalendario), preco_nacional_semanal[semana] = ultima)
VAR antes  = CALCULATE([Preço nacional (R$)], REMOVEFILTERS(dCalendario), preco_nacional_semanal[semana] = ultima - 364)
RETURN DIVIDE(atual - antes, antes)

-- Paridade semana a semana (como no painel), depois média do período. Regra prática: etanol compensa abaixo de ~70%.
Paridade etanol/gasolina =
AVERAGEX(
    VALUES(preco_nacional_semanal[semana]),
    VAR e = CALCULATE(AVERAGE(preco_nacional_semanal[preco]), REMOVEFILTERS(dProdutoPreco), preco_nacional_semanal[produto] = "ETANOL_HIDRATADO")
    VAR g = CALCULATE(AVERAGE(preco_nacional_semanal[preco]), REMOVEFILTERS(dProdutoPreco), preco_nacional_semanal[produto] = "GASOLINA_C")
    RETURN DIVIDE(e, g)
)

-- Preço por UF: média ponderada pelo nº de postos pesquisados (derivado).
Preço médio UF (R$) =
VAR postos = SUM(preco_semanal_uf[n_postos])
RETURN IF(
    HASONEVALUE(dProdutoPreco[produto]) && postos > 0,
    DIVIDE(SUMX(preco_semanal_uf, preco_semanal_uf[preco_medio] * preco_semanal_uf[n_postos]), postos)
)

Postos pesquisados por semana (média) =
DIVIDE(SUM(preco_semanal_uf[n_postos]), DISTINCTCOUNT(preco_semanal_uf[semana]))

-- UF com amostra pequena não entra no ranking. Limite 30 = o mesmo dos combustíveis líquidos principais do painel
-- (para GLP, GNV, aditivada e S500 o painel usa 10; ajuste o número se for ver esses produtos).
Preço UF (amostra ok) (R$) =
IF([Postos pesquisados por semana (média)] >= 30, [Preço médio UF (R$)])

Amplitude entre UFs (R$) =
MAXX(VALUES(dUF[uf]), [Preço UF (amostra ok) (R$)]) - MINX(VALUES(dUF[uf]), [Preço UF (amostra ok) (R$)])
```

### 4.2 Consumo (vendas das distribuidoras, ANP)
```dax
Volume (mil m³) = DIVIDE(SUM(consumo_uf_mensal[volume_m3]), 1000)

Meses com dado = DISTINCTCOUNT(consumo_uf_mensal[mes])

Volume ano anterior (mil m³) = CALCULATE([Volume (mil m³)], SAMEPERIODLASTYEAR(dCalendario[Data]))

-- Em visual por ANO, ano incompleto (menos de 12 meses) não é comparável: fica vazio em vez de mostrar queda falsa.
Variação anual (%) =
IF(
    HASONEVALUE(dCalendario[Ano]) && [Meses com dado] < 12,
    BLANK(),
    DIVIDE([Volume (mil m³)] - [Volume ano anterior (mil m³)], [Volume ano anterior (mil m³)])
)

Participação (%) =
DIVIDE([Volume (mil m³)], CALCULATE([Volume (mil m³)], ALLSELECTED(consumo_uf_mensal[produto])))

-- População existe por UF e ANO. O IBGE não tem estimativa para 2022 e 2023: nesses anos a medida fica vazia (não inventamos).
Habitantes =
IF(
    HASONEVALUE(dCalendario[Ano]),
    CALCULATE(SUM(populacao_uf_ano[populacao]), TREATAS(VALUES(dCalendario[Ano]), populacao_uf_ano[ano]))
)

Litros por habitante = DIVIDE(SUM(consumo_uf_mensal[volume_m3]) * 1000, [Habitantes])
```
Antes de usar "Litros por habitante" para GLP, confira a unidade dessa linha na tabela `consumo_uf_mensal` — o botijão é vendido
em massa (kg) em outras tabelas da ANP; use a medida só para gasolina C, etanol e diesel.

Municípios (tabela `consumo_municipio_ultimo_ano`, um ano só):
```dax
Por habitante (mun.) = DIVIDE(SUM(consumo_municipio_ultimo_ano[quantidade]), SUM(consumo_municipio_ultimo_ano[populacao]))
```
Em tabelas/rankings, use a medida com filtro de visual `populacao >= 20000` (municípios pequenos oscilam muito).

### 4.3 Anomalias
```dax
Alertas de preço = SUM(alertas_preco_agregado[alertas])

Alertas confirmados (regra + modelo) =
CALCULATE([Alertas de preço], alertas_preco_agregado[nivel] = "confirmado")

Municípios com alerta de vendas = DISTINCTCOUNT(alertas_vendas_municipio[cod_ibge])

Municípios estruturais =
CALCULATE(DISTINCTCOUNT(alertas_vendas_municipio[cod_ibge]), alertas_vendas_municipio[tipo] = "estrutural")
```
**Não existe "taxa de alerta" aqui:** a tabela agregada só guarda contagens de alertas, não o total de observações. A taxa
(0,54% na gasolina, etc.) vem do script 23. Não calcule uma taxa dividindo por outra coisa.

### 4.4 Previsão
```dax
Preço previsto (R$)  = IF(HASONEVALUE(dProdutoPreco[produto]), AVERAGE(previsao_12_semanas[previsto]))
Limite inferior (R$) = IF(HASONEVALUE(dProdutoPreco[produto]), AVERAGE(previsao_12_semanas[inferior]))
Limite superior (R$) = IF(HASONEVALUE(dProdutoPreco[produto]), AVERAGE(previsao_12_semanas[superior]))
```

### 4.5 ICMS ad rem (descritivo)
```dax
-- Valor em vigor na data do eixo (degraus). "GASOLINA_ANIDRO" e "DIESEL_BIODIESEL" são os nomes da norma do Confaz;
-- ligar a gasolina C e ao diesel S10 é uma SUPOSIÇÃO declarada no dicionário de dados.
ICMS ad rem vigente - gasolina (R$/L) =
VAR d   = MAX(dCalendario[Data])
VAR vig = CALCULATE(MAX(icms_ad_rem[vigencia_inicio]),
              FILTER(ALL(icms_ad_rem), icms_ad_rem[produto] = "GASOLINA_ANIDRO" && icms_ad_rem[vigencia_inicio] <= d))
RETURN IF(ISBLANK(vig), BLANK(),
    CALCULATE(MAX(icms_ad_rem[valor]),
              FILTER(ALL(icms_ad_rem), icms_ad_rem[produto] = "GASOLINA_ANIDRO" && icms_ad_rem[vigencia_inicio] = vig)))
```
(Copie e troque `GASOLINA_ANIDRO` por `DIESEL_BIODIESEL` para a versão do diesel.) Antes de 05/2023 o ICMS era percentual
por estado e **não está carregado**: a medida fica vazia até lá, e isso deve aparecer escrito na página.

---

## 5. Páginas (tema e layout)

**Tema:** *Exibição → Temas → Procurar temas* → `docs/powerbi/tema_fuel_intelligence.json` (mesmas cores do painel:
gasolina azul, etanol verde, diesel laranja). Tela 16:9, fundo cinza-claro, cartões e gráficos brancos com cantos arredondados.

**Em toda página:** título à esquerda, segmentação de **Data** (intervalo) e, nas páginas de preço, de **Produto** (`dProdutoPreco[nome]`,
seleção única — a medida exige um produto), e uma caixa de texto no rodapé com a fonte e o tipo do dado.

### Página 1 — Visão geral
- **Segmentação de produto** (única, lista) e **de data** (intervalo; padrão: a partir de dez/2018).
- **4 cartões:** `Preço atual (R$)`, `Variação 4 semanas (%)`, `Variação 52 semanas (%)`, `Paridade etanol/gasolina`
  (a paridade com formatação de porcentagem; o cartão de paridade não depende do produto selecionado).
- **Gráfico de linhas:** eixo X `dCalendario[Data]` (contínuo), valores `Preço nacional (R$)`. A linha **deve** mostrar interrupções
  (nas propriedades da linha: *Mostrar itens sem dados* desligado e "conectar pontos" desligado).
- **Caixa de texto:** "Semanas sem coleta da ANP e semanas de cobertura insuficiente aparecem como interrupção na linha, não como dado inventado."
- Rodapé: "Fonte: ANP (Real). Média nacional ponderada por nº de postos = Derivado."

### Página 2 — Preços por UF
- **Barras horizontais:** eixo `dUF[uf]`, valor `Preço UF (amostra ok) (R$)`, ordenado do maior para o menor; segmentação de data = últimas 4 semanas.
- **Cartão:** `Amplitude entre UFs (R$)`.
- **Matriz:** linhas UF, colunas ano, valor `Preço médio UF (R$)` (mapa de calor pela formatação condicional).
- Nota: "UFs com menos de 30 postos pesquisados por semana ficam de fora do ranking."

### Página 3 — Consumo
- **Segmentação de produto** (de `consumo_uf_mensal[produto]`, múltipla), de UF (`dUF[uf]`).
- **Linhas:** X `dCalendario[Ano]`, valor `Volume (mil m³)`, legenda `produto`. Anos incompletos aparecem com rótulo "parcial" na nota.
- **Área 100% empilhada:** composição por produto (`Participação (%)`).
- **Colunas:** `Litros por habitante` por UF no último ano com população (gasolina C, etanol, diesel).
- **Matriz de sazonalidade:** linhas `MesNome`, colunas `Ano`, valor `Volume (mil m³)`.
- Nota obrigatória no topo: "Vendas das distribuidoras, não consumo final: a atribuição a UF/município pode não coincidir com o local de uso."

### Página 4 — Mapa e segmentos de municípios
- **Mapa (bolhas):** latitude/longitude de `municipios_centroides`, tamanho = `n_postos_anp` (de `mercado_municipio`),
  legenda = `segmentos_municipios[nome_grupo]`. Mapa de **ponto**, não de preenchimento (por isso o passo do `28`).
- **Tabela:** `segmentos_perfil` (municípios, população mediana, PIB per capita, postos/100 mil, litros/posto/mês).
- **Nota:** "Silhueta 0,28: separação fraca (continuum). Os grupos descrevem tendências, não categorias rígidas. Só municípios com ≥ 20 mil habitantes."

### Página 5 — ICMS (descritivo)
- **Linhas (dois gráficos empilhados, mesmo eixo X):** em cima o preço de gasolina C (`Preço nacional (R$)` com produto fixo);
  embaixo `ICMS ad rem vigente - gasolina (R$/L)` (degraus). Dois gráficos alinhados em vez de eixo secundário: eixo duplo
  sugere relação visual forçada.
- **Tabela:** `icms_ad_rem` completa (produto, valor, unidade, vigência, norma, fonte_url, tipo_dado).
- **Texto fixo:** "Relação descritiva. O teste de repasse (6 semanas antes/depois) foi inconclusivo; este painel não afirma causa."

### Página 6 — Anomalias e previsão
- **Anomalias:** cartões `Alertas de preço` e `Alertas confirmados`; colunas empilhadas por `nivel` ao longo do tempo; barras por `motivo`;
  tabela de municípios com alerta de vendas (`nome`, `uf`, `grupo`, `razao`, `tipo`).
- **Previsão (gasolina C, etanol, diesel S10):** linha com `Preço nacional (R$)` (histórico) + `Preço previsto (R$)` + `Limite inferior/superior`
  (tracejadas, claras). O Power BI não tem faixa nativa; três linhas bastam.
- **Tabela:** `previsao_metricas` (razão contra a ingênua por horizonte).
- **Texto:** "Gasolina: a previsão ingênua não é superada. Etanol: ganho só nas primeiras 1–4 semanas. Diesel: ganho pequeno, não testado quanto à significância. Intervalo = erros históricos, não testado fora da amostra."
  (Se rodar o `25` de novo e os resultados mudarem, atualize este texto.)

---

## 6. Finalizando
1. **Salvar** como `powerbi/fuel_intelligence.pbix` (pasta `powerbi/` na raiz do projeto).
2. **Exportar para PDF** (*Arquivo → Exportar → PDF*) e tirar prints de cada página para o README (Etapa 6).
3. `.pbix` com dados importados é um binário de alguns MB: tudo bem para o GitHub (dados já são agregados, sem CNPJ de posto).
   O parâmetro `PastaDados` fica apontando para o seu caminho; quem abrir precisa atualizá-lo (isso vai no README).
4. Publicar no Power BI Service exige conta de trabalho/escola; **não é necessário**. O link público do portfólio é o painel Streamlit.

---

## 7. Validação (o que me mandar)

**7.1 Os números devem bater com o painel Streamlit** (com a data fixada na última semana):
| Item | Valor esperado (painel de 21/12/2026) |
|---|---|
| Gasolina comum — `Preço atual (R$)` | R$ 6,50 (semana de 30/11/2026) |
| Gasolina C aditivada | R$ 6,73 |
| Etanol hidratado | R$ 4,50 (última semana com dado: 23/11/2026) |
| Diesel S10 | R$ 7,27 (23/11/2026) |
| Diesel S500 | R$ 7,02 |
| Município × produto | Gasolina C, população mínima 20.000: **1.745 municípios** no ano 2024 |
| Alertas de preço, gasolina C (soma total) | 9.832 (valor impresso pelo script 23 na época; se você rodou o 23 de novo, compare com a saída atual) |

Diferença de centavos pode ser arredondamento, **mas diferença maior que isso é bug** (da medida ou do filtro). Não ajuste o DAX para "forçar" o número.

**7.2 Me mande:** um print de cada uma das 6 páginas, a tela do **modelo** (Exibição de modelo, mostrando os relacionamentos) e a lista de erros, se houver.

**7.3 Se um número não bater, cheque nesta ordem:**
1. Há **um** produto selecionado? (a medida devolve vazio com vários.)
2. A segmentação de data está cortando a última semana?
3. Algum relacionamento ficou em branco por tipo de dado diferente (`cod_ibge` texto × número, `semana` data × data/hora)?
4. Se for o `Preço atual`: a "última semana com dado" é a esperada? (cartão auxiliar `Última semana com dado`)

---

## 8. Opcional — conectar direto ao PostgreSQL (para mostrar domínio de SQL)

Use **depois** da versão Parquet validada. Não substitui o `.pbix` principal.

1. *Obter dados → Banco de dados PostgreSQL*. Servidor `localhost`, banco = o mesmo `DB_NAME` do seu `.env`.
2. Modo **Importar** (não DirectQuery: as views agregam milhões de linhas e ficariam lentas).
3. Credenciais: o Power BI pergunta na hora, no ambiente *Banco de dados*. **Não escreva usuário/senha em nenhum arquivo do repositório
   e não os envie a ninguém.** O `.pbix` guarda só servidor e nome do banco.
4. Tabelas/views a carregar: `marts.preco_semanal_uf` e `marts.mercado_municipio` (as mesmas que alimentam os Parquets).
5. O Power BI pode pedir para instalar o provedor **Npgsql** na primeira conexão (verifique na tela de erro; não confirmei a versão exigida).
6. Valide: a soma de `n_postos` e a contagem de linhas devem coincidir com o Parquet correspondente.

Mostre este `.pbix` apenas em entrevista (ele só abre na sua máquina). O arquivo publicado no GitHub é o da versão Parquet.
