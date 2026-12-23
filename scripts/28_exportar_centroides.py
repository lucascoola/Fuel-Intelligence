"""
Etapa 5 (Power BI): gera o ponto de cada município (latitude e longitude) para o mapa de bolhas do Power BI.

Por que: o Power BI não lê GeoJSON direto (o "mapa de formas" pede TopoJSON). Um ponto por município resolve o mapa
nacional sem depender de geocodificação por nome (que erra em homônimos, como as várias "Santa Luzia").
Usamos o "ponto representativo" do polígono: garantidamente DENTRO do município (o centroide pode cair fora em cidades
de formato irregular). É Derivado da malha do IBGE (Real).

Pré-requisito: python scripts/27_exportar_dados_app.py  (gera app/data/malha.geojson)
Uso:           python scripts/28_exportar_centroides.py
Saída:         app/data/municipios_centroides.parquet  (cod_ibge, lat, lon)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import geopandas as gpd
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
ENTRADA = RAIZ / "app" / "data" / "malha.geojson"
SAIDA = RAIZ / "app" / "data" / "municipios_centroides.parquet"


def centroides(g: gpd.GeoDataFrame) -> pd.DataFrame:
    """Uma linha por município: cod_ibge (texto de 7 dígitos), lat e lon em graus (WGS84)."""
    p = g.geometry.representative_point()
    return pd.DataFrame({"cod_ibge": g["cod_ibge"].astype(str).str.zfill(7), "lat": p.y.round(4), "lon": p.x.round(4)})


def main() -> None:
    if not ENTRADA.exists():
        sys.exit(f"Não achei {ENTRADA}. Rode antes: python scripts/27_exportar_dados_app.py")
    g = gpd.read_file(ENTRADA)
    out = centroides(g)
    out.to_parquet(SAIDA, index=False)
    print(f"{len(out):,} municípios -> {SAIDA}")
    print(f"lat {out['lat'].min():.2f} a {out['lat'].max():.2f} | lon {out['lon'].min():.2f} a {out['lon'].max():.2f}  (Brasil: lat -34 a 6, lon -74 a -34)")


if __name__ == "__main__":
    main()
