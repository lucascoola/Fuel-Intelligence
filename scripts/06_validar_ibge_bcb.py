"""
Passo 1.5 (validação) — Confere os dados do IBGE e do Banco Central sem alterá-los.

Critérios:
- códigos de município: 5.571 = 5.569 municípios + Distrito Federal + Fernando de Noronha
  (Boa Esperança do Norte/MT foi instalado em 01/01/2025, por isso falta nos anos anteriores);
- população e PIB: ~5.570 municípios por ano, com o total nacional para conferir com o IBGE;
- malha: ~5.570 polígonos;
- BCB: primeira e última data de cada série e buracos suspeitos (dólar: mais de 5 dias sem cotação).
"""

import json
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
IBGE = RAIZ / "data" / "raw" / "ibge"
BCB = RAIZ / "data" / "raw" / "bcb"


def ler(caminho: Path):
    return json.loads(caminho.read_text(encoding="utf-8"))


def validar_ibge() -> None:
    print("=== IBGE ===")
    mun = IBGE / "municipios.json"
    if mun.exists():
        print(f"Municípios: {len(ler(mun))} (esperado: 5571)")
    else:
        print("Municípios: arquivo não encontrado")

    for nome in ("populacao", "pib"):
        print(f"\n{nome}:")
        for arq in sorted((IBGE / nome).glob("*.json")):
            dados = ler(arq)
            series = dados[0]["resultados"][0]["series"]
            # Valores vêm como texto; "..." ou "-" significam sem dado e viram NaN.
            valores = pd.to_numeric(pd.Series([list(s["serie"].values())[0] for s in series]), errors="coerce")
            unidade = dados[0].get("unidade", "")
            print(f"  {arq.stem}: {len(series)} municípios | {valores.isna().sum()} sem valor | "
                  f"total Brasil = {valores.sum():,.0f} {unidade}".replace(",", "."))

    malha = IBGE / "malha_municipios_br.geojson"
    if malha.exists():
        print(f"\nMalha: {len(ler(malha)['features'])} polígonos (esperado: ~5570)")


def validar_bcb() -> None:
    print("\n=== Banco Central ===")
    for pasta in sorted(p for p in BCB.iterdir() if p.is_dir()):
        registros = [r for arq in sorted(pasta.glob("*.json")) for r in ler(arq)]
        if not registros:
            print(f"{pasta.name}: vazio")
            continue
        df = pd.DataFrame(registros)
        df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
        df = df.drop_duplicates("data").sort_values("data")
        maior_buraco = df["data"].diff().max()
        print(f"{pasta.name}: {len(df)} registros | {df['data'].min():%d/%m/%Y} a {df['data'].max():%d/%m/%Y} | "
              f"maior intervalo entre datas: {maior_buraco.days} dias | último valor: {df['valor'].iloc[-1]}")


if __name__ == "__main__":
    validar_ibge()
    validar_bcb()
