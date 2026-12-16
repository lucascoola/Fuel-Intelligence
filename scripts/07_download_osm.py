"""
Passo 1.6 — Baixa os postos (amenity=fuel) do OpenStreetMap, um arquivo por UF.
Leva alguns minutos por causa das pausas entre consultas: é proposital.

Uso:
    python scripts/07_download_osm.py
"""

import logging

from fuel_intel.ingestion import osm


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    logging.info("Resumo OSM: %s", osm.executar())


if __name__ == "__main__":
    main()
