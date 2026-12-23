# Fuel Intelligence: relatório executivo

_Dados públicos reais (ANP, IBGE, Banco Central, CONFAZ). Preços até a semana de 2026-11-30. Gerado automaticamente a partir dos dados do painel._

## 1. Preços ao consumidor
| Produto | Última semana com dado | Preço nacional | 4 semanas | 52 semanas |
|---|---|---|---|---|
| Gasolina comum (C) | 2026-11-30 | R$ 6,50 | +0,0% | +4,9% |
| Gasolina C aditivada | 2026-11-30 | R$ 6,73 | +0,4% | +5,3% |
| Etanol hidratado | 2026-11-23 | R$ 4,50 | +3,0% | +1,0% |
| Diesel S10 | 2026-11-23 | R$ 7,27 | -0,7% | +19,0% |
| Diesel S500 | 2026-11-30 | R$ 7,02 | -1,0% | +15,8% |

Paridade etanol/gasolina: **69,3%** na última semana comum, contra média histórica de 73,0%. Abaixo de 70% o etanol costuma compensar; esse limiar é uma regra prática, não uma garantia.

Preço nacional é média das UFs ponderada pelo nº de postos, não estatística oficial da ANP. Semanas com cobertura insuficiente ficam em branco.

## 2. Diferença entre estados
Na semana de 2026-11-30, entre as 16 UFs com ao menos 30 postos pesquisados, as mais baratas para gasolina C foram RS (R$ 6,14), MA (R$ 6,21), PB (R$ 6,26); as mais caras, RO (R$ 7,37), CE (R$ 6,77), AL (R$ 6,70). A amplitude é de R$ 1,23.

## 3. Vendas por produto
Último ano completo: **2025**. São vendas das distribuidoras, não consumo final. GLP e GNV têm unidades próprias; confira antes de comparar.

| Produto | Volume (mil m³) |
|---|---|
| Óleo diesel | 69.477 |
| Gasolina C | 46.654 |
| Etanol hidratado | 21.239 |
| GLP | 13.901 |
| Querosene de aviação | 7.401 |
| Óleo combustível | 1.083 |
| Gasolina de aviação | 42 |
| Querosene iluminante | 1 |

## 4. Anomalias
Alertas de preço (posto × semana) no histórico: Etanol hidratado: 14.115; Gasolina comum (C): 9.832; Diesel S10: 9.070.

Alertas de vendas: 262 municípios com ao menos um alerta. São candidatos a investigação, não irregularidades comprovadas.

## 5. Previsão de 12 semanas
A previsão termina na última semana observada em comum entre os produtos, por isso os preços-base podem ter datas diferentes.

| Produto | Modelo | Último preço | Semana prevista | Previsto (faixa) |
|---|---|---|---|---|
| Gasolina comum (C) | ingenuo | R$ 6,50 | 2027-02-15 | R$ 6,50 (R$ 6,29 a R$ 7,04) |
| Etanol hidratado | arima | R$ 4,50 | 2027-02-15 | R$ 4,56 (R$ 4,22 a R$ 4,89) |
| Diesel S10 | arima | R$ 7,27 | 2027-02-15 | R$ 7,27 (R$ 6,80 a R$ 8,61) |

A faixa expressa incerteza estatística; choques de política, câmbio e petróleo não são previsíveis.

## 6. Perfis de município (K-means, 4 grupos)
Só municípios com dados suficientes entram (a soma não é a população do país).

| Grupo | Municípios | População |
|---|---|---|
| Pequenas, renda alta, volume médio | 578 | 24.584.352 |
| Pequenas, renda média-baixa, volume intermediário | 452 | 19.672.795 |
| Pequenas, baixa renda, baixo volume | 372 | 14.064.124 |
| Grandes cidades | 351 | 123.830.227 |

## Limitações
- A ANP pesquisa uma amostra de municípios por semana; não há coleta de 24/08 a 12/10 de 2020.
- Vendas são das distribuidoras, não o consumo final. Não há análise de margem (preço de compra vazio na fonte).
- ICMS ad rem só a partir de mai/2023; a relação com o preço é descritiva, sem causalidade.
- Alertas e previsões são ferramentas de triagem, não conclusões.
