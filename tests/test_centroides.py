"""Teste do ponto representativo com polígonos artificiais (sem malha real)."""
import importlib.util
from pathlib import Path

import geopandas as gpd
from shapely.geometry import Polygon

spec = importlib.util.spec_from_file_location("s28", Path(__file__).resolve().parents[1] / "scripts" / "28_exportar_centroides.py")
s28 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s28)


def test_ponto_cai_dentro_mesmo_em_poligono_em_L():
    em_l = Polygon([(0, 0), (10, 0), (10, 1), (1, 1), (1, 10), (0, 10)])      # o centroide deste "L" cai fora do polígono
    g = gpd.GeoDataFrame({"cod_ibge": ["1100015", 3550308]}, geometry=[em_l, Polygon([(0, 0), (1, 0), (1, 1)])], crs="EPSG:4326")
    out = s28.centroides(g)
    assert list(out["cod_ibge"]) == ["1100015", "3550308"]
    assert em_l.contains(gpd.points_from_xy([out["lon"][0]], [out["lat"][0]])[0])
    assert not em_l.contains(em_l.centroid)    # confirma que o centroide simples falharia
