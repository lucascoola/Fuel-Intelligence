"""Gera reports/relatorio_executivo.md a partir dos Parquets em app/data.

Rode:  python scripts/29_gerar_relatorio_executivo.py
Todos os números saem dos dados; nada é digitado à mão.
"""
import json
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
from fuel_intel.relatorio import montar  # noqa: E402

DADOS = RAIZ / "app" / "data"
NOMES = ["preco_nacional_semanal", "preco_semanal_uf", "consumo_uf_mensal", "alertas_preco_agregado",
         "alertas_vendas_municipio", "previsao_12_semanas", "segmentos_municipios"]

d = {n: pd.read_parquet(DADOS / f"{n}.parquet") for n in NOMES}
meta = json.loads((DADOS / "meta.json").read_text(encoding="utf-8"))
saida = RAIZ / "reports" / "relatorio_executivo.md"
saida.parent.mkdir(exist_ok=True)
saida.write_text(montar(d, meta), encoding="utf-8")
print(f"Relatório gerado em {saida} ({saida.stat().st_size} bytes). Abra e leia antes de usar.")
