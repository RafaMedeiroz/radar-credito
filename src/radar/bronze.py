"""Camada bronze: guarda cada arquivo da CVM exatamente como veio, com data e hash.

Nunca sobrescreve. Um arquivo só é gravado de novo se o conteúdo mudou, e a versão
anterior continua guardada. Isso importa porque a CVM publica só a última versão de cada
balanço: sem o bronze, uma revisão feita depois apaga o número que era público antes.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import shutil
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

from . import config

COLUNAS = ["conjunto", "ano", "arquivo", "sha256", "bytes", "baixado_em", "origem"]


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def manifesto(raiz: Path) -> pd.DataFrame:
    p = raiz / "manifesto.csv"
    if not p.exists():
        return pd.DataFrame(columns=COLUNAS)
    return pd.read_csv(p, dtype=str).astype({"ano": int, "bytes": int})


def registrar(raiz: Path, conjunto: str, ano: int, arquivo: Path, origem: str, quando: str | None = None) -> str:
    """Guarda `arquivo` no bronze se for novo. Devolve 'novo' ou 'igual'."""
    sha = _sha256(arquivo)
    man = manifesto(raiz)
    anteriores = man[(man.conjunto == conjunto) & (man.ano == ano)].sort_values("baixado_em")
    if len(anteriores) and anteriores.iloc[-1].sha256 == sha:
        return "igual"
    quando = quando or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    destino = raiz / conjunto / str(ano) / f"{quando}_{sha[:12]}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(arquivo, destino)
    linha = {"conjunto": conjunto, "ano": ano, "arquivo": destino.relative_to(raiz).as_posix(), "sha256": sha,
             "bytes": destino.stat().st_size, "baixado_em": quando, "origem": origem}
    man = pd.concat([man, pd.DataFrame([linha])], ignore_index=True)
    tmp = raiz / "manifesto.csv.tmp"
    man.to_csv(tmp, index=False)
    tmp.replace(raiz / "manifesto.csv")
    return "novo"


def baixar(raiz: Path, conjunto: str, ano: int, timeout: int = 300) -> str:
    """Baixa um arquivo da CVM e registra. Devolve 'novo', 'igual' ou 'ausente'."""
    url = config.URL[conjunto].format(ano=ano)
    tmp = raiz / ".tmp" / f"{conjunto}_{ano}.zip"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "radar-credito"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return "ausente"
        raise
    try:
        return registrar(raiz, conjunto, ano, tmp, origem=url)
    finally:
        tmp.unlink(missing_ok=True)


def importar_pasta(raiz: Path, pasta: Path) -> dict[str, int]:
    """Registra zips já baixados (nome original da CVM), usando a data do arquivo como data do download."""
    cont = {"novo": 0, "igual": 0}
    for conjunto in config.URL:
        for arq in sorted(Path(pasta).glob(f"{conjunto}_cia_aberta_*.zip")):
            ano = int(arq.stem.rsplit("_", 1)[1])
            quando = dt.datetime.fromtimestamp(arq.stat().st_mtime, dt.timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
            cont[registrar(raiz, conjunto, ano, arq, origem=f"importado:{arq.name}", quando=quando)] += 1
    return cont


def mais_recentes(raiz: Path, conjunto: str, ate: str | None = None) -> list[tuple[int, Path, str]]:
    """Para cada ano, o arquivo mais recente (ou o mais recente baixado até a data `ate`)."""
    man = manifesto(raiz)
    man = man[man.conjunto == conjunto]
    if ate:
        man = man[man.baixado_em <= ate]
    ult = man.sort_values("baixado_em").groupby("ano").tail(1).sort_values("ano")
    return [(int(r.ano), raiz / r.arquivo, r.sha256) for r in ult.itertuples()]
