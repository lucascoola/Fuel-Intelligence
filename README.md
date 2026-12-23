<<<<<<< HEAD
# Fuel Intelligence

Plataforma de inteligência de mercado de combustíveis no Brasil, construída **só com dados públicos reais** (ANP, IBGE, Banco Central, CONFAZ e OpenStreetMap). O projeto cobre o ciclo completo de dados: coleta, engenharia, análise exploratória, modelagem, painel interativo e relatório em Power BI.

> Painel Streamlit:(https://fuel-intelligence-v5mxanj2uztvamenk9ctyw.streamlit.app/) · Relatório Power BI: `powerbi/fuel_intelligence.pbix`

## O que ele responde

| Módulo | Pergunta | Onde ver |
|---|---|---|
| Preços | Quanto custa cada combustível, onde e como evoluiu? | Streamlit: Visão geral e Preços · Power BI: páginas 1 e 2 |
| Geografia | Quais municípios consomem mais, e como se agrupam? | Streamlit: Consumo, Mapa, Segmentos · Power BI: páginas 3 e 4 |
| Tributos | Como o ICMS ad rem se compara ao preço? | Streamlit: ICMS · Power BI: página 5 |
| Anomalias | Que preços e vendas fogem do padrão? | Streamlit: Anomalias · Power BI: página 6 |
| Previsão | Qual o preço esperado nas próximas 12 semanas? | Streamlit: Previsão · Power BI: página 6 |

## Arquitetura

```
ANP / IBGE / BCB / CONFAZ / OSM  →  data/raw
        →  limpeza e padronização (Pandas)  →  data/interim (Parquet)
        →  PostgreSQL + PostGIS (esquema estrela em `core`, views em `marts`)
        →  modelos (Scikit-learn, statsmodels)  →  app/data/*.parquet
        →  Streamlit  e  Power BI
```

- **Scripts numerados** em `scripts/` (01 a 28) rodam o pipeline em ordem; cada coleta tem um script de validação.
- **Código reutilizável** em `src/fuel_intel/` (processamento, cobertura, modelos) com testes em `tests/`.
- **SQL** em `sql/`; **dicionário de dados** em `docs/data_dictionary.md`; **guia do Power BI** em `docs/powerbi/`.

## Decisões de método

- **Rótulos de dado:** Real, Derivado, Estimado e Simulado. Simulado aparece só em testes, nunca em resultados.
- **Cobertura mínima:** uma UF só entra na média com amostra suficiente de postos (30 nos produtos principais, 10 nos demais). Semanas sem cobertura ficam **em branco**, não são preenchidas.
- **Preço nacional:** média das UFs ponderada pelo número de postos pesquisados. Não é estatística oficial da ANP.
- **Anomalias:** regra robusta (z-score com MAD) combinada com Isolation Forest. São candidatos a investigação, não prova de irregularidade.
- **Previsão:** validação walk-forward a partir de 2022. Um modelo só substitui a previsão ingênua se ganhar por pelo menos 3%.
- **Segmentação:** K-means com 4 grupos de municípios (silhouette 0,28; estabilidade ARI 0,93).

## Resultados de referência (última semana disponível)

Gasolina comum R$ 6,50 · etanol R$ 4,50 · diesel S10 R$ 7,27 · paridade etanol/gasolina de 73% · 1.745 municípios com 20 mil habitantes ou mais no painel de consumo · 9.832 alertas de preço de gasolina no histórico. Esses valores foram conferidos entre o Streamlit e o Power BI.

Na previsão, a gasolina fica com o modelo ingênuo; etanol e diesel S10 usam ARIMA(1,1,1). O ganho do diesel é pequeno (erro de 92% a 97% do ingênuo) e não foi testado quanto à significância.

## Limitações (leia antes de usar os números)

- A ANP pesquisa uma **amostra** de municípios por semana, e não há coleta de 24/08 a 12/10 de 2020.
- **Vendas** são das distribuidoras, registradas onde a distribuidora está, não o consumo final.
- A população do IBGE não existe para 2022 e 2023.
- O ICMS ad rem só está carregado a partir de mai/2023. A relação com o preço é **descritiva**, sem prova de causa. O mapeamento ANIDRO/BIODIESEL para gasolina C/diesel S10 é uma suposição.
- Não há análise de margem: o preço de compra vem vazio na fonte.

## Como rodar

```bash
python -m venv .venv && .venv\Scripts\activate      # Windows
pip install -r requirements.txt
copy .env.example .env                               # preencha localmente; nunca vai para o Git
pytest                                               # testes
streamlit run app/main.py                            # painel (usa app/data/*.parquet já incluídos)
```

Para reconstruir tudo do zero, rode os scripts de `scripts/` em ordem (a coleta precisa de internet e o banco de PostgreSQL 16 com PostGIS). Os dados brutos não ficam no repositório: qualquer pessoa os baixa de novo com os scripts.

## Stack

Python 3.12 · Pandas · NumPy · PostgreSQL/PostGIS · Scikit-learn · statsmodels · GeoPandas · Plotly · Streamlit · Power BI · Git

## Autor

Lucas Eduardo Cancio Salvo · projeto de portfólio em análise de dados.
=======
# Fuel-Intelligence
Objetivo do projeto  Construir uma plataforma que utilize dados públicos e reais para analisar o mercado brasileiro de combustíveis, identificando padrões, oportunidades comerciais, anomalias de preços, tendências e possíveis impactos tributários.
>>>>>>> f7fc1efbd19660b704bc24266cfe0b85fec0c6ce
