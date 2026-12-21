"""Parâmetros do projeto: pastas, endereços da CVM e regras de decisão."""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

URL = {
    "dfp": "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{ano}.zip",
    "ipe": "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_{ano}.zip",
}
PRIMEIRO_ANO = {"dfp": 2015, "ipe": 2015}

DIA_DECISAO = "04-30"   # a lista é feita em 30/abr, um mês depois do prazo da DFP (Res. CVM 80, art. 30)
TOPO = 0.10             # fração da lista que o analista revisa (nível alto)
ATENCAO = 0.25          # até aqui: nível atenção; o resto: nível baixo
INICIO_TESTE = 2021     # 2016–2020: ajuste; 2021 em diante: teste
CARENCIA_DIAS = 1826    # 5 anos sem sinal antes do pedido para contar como processo novo


def raiz_dados(raiz: str | Path | None = None) -> Path:
    return Path(raiz or os.environ.get("RADAR_DADOS") or Path.cwd() / "dados")


def pastas(raiz: str | Path | None = None) -> dict[str, Path]:
    r = raiz_dados(raiz)
    return {k: r / k for k in ("bronze", "silver", "gold", "produto")}


def anos(conjunto: str, hoje: dt.date | None = None) -> range:
    """Anos publicados: a DFP de um ano sai no ano seguinte; o IPE do ano corrente já existe."""
    hoje = hoje or dt.date.today()
    ultimo = hoje.year - 1 if conjunto == "dfp" else hoje.year
    return range(PRIMEIRO_ANO[conjunto], ultimo + 1)


def data_decisao(ano: int) -> str:
    return f"{ano}-{DIA_DECISAO}"
