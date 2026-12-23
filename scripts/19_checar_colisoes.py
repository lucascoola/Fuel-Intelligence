"""
Conferência pontual (Etapa 2, vendas por município). Mostra:
  1. como o IBGE oficial chama os municípios que colidiram (Barro x Barroquinha etc.), para ver se a falha é nossa;
  2. as vendas de Tabocão (TO) por ano e produto, para julgar se os 6,7 milhões de litros fazem sentido.
Uso: python scripts/19_checar_colisoes.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pandas as pd

from fuel_intel.database.conexao import conectar
from fuel_intel.processing.municipios import SAIDA_DIM

pd.set_option("display.width", 200)
dim = pd.read_parquet(SAIDA_DIM)
print("=== Dimensão oficial (colunas:", list(dim.columns), ") ===")
alvo = ["BARRO", "BARROQUINHA", "CHORO", "CHOROZINHO", "JAGUARIBE", "JAGUARIBARA", "ARARA", "ARARUNA", "ARAGUAINA", "ARAGUATINS"]
print(dim[dim["chave"].str.upper().isin(alvo) & dim["uf"].isin(["CE", "PB", "TO"])][["cod_ibge", "uf", "nome", "chave"]].sort_values("cod_ibge").to_string(index=False))

print("\n=== Vendas de Tabocão (TO), 1708254 ===")
with conectar() as con:
    t = pd.read_sql("select ano, produto, round(quantidade/1e6, 2) as milhoes from core.fato_venda_municipio "
                    "where cod_ibge = '1708254' order by produto, ano", con)
print(t.pivot(index="ano", columns="produto", values="milhoes").to_string())
