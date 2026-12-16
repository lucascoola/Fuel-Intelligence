# data/reference

Tabelas montadas **à mão** a partir de normas e publicações oficiais. Diferente de `data/raw`,
esta pasta VAI para o Git, porque não existe script que a baixe: ela é a fonte.

Regras:
- cada linha tem `fonte_url` (de onde veio o número) e `tipo_dado` (Real, Derivado, Estimado ou Simulado);
- nenhum valor é inventado: o que não foi conferido fica fora da tabela, listado em "Pendências".

## icms_ad_rem.csv

ICMS monofásico, valor fixo nacional por litro (ou por kg, no GLP), desde 2023.
Antes disso o ICMS era percentual e variava por estado: essa fase não está aqui.
O etanol hidratado continua com ICMS percentual por estado e também não está aqui.

Pendências:
- conferir no texto dos Convênios 112 e 113/2025 se 2026 começou em 01/01 ou 01/02;
- valores do GLP de 2023 a 2025 (Convênio 199/2022 e atualizações).
