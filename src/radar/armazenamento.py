"""Armazenamento durável do bronze e do produto em releases do próprio GitHub.

Por que assim: o cache do GitHub Actions apaga o que fica 7 dias sem uso, e o histórico do
bronze é justamente o que não pode sumir. Um release do repositório guarda arquivos de até
2 GB cada, sem prazo, e o workflow escreve nele com o GITHUB_TOKEN que já existe, sem conta
nem segredo novo.

- Release `dados-bronze`: um arquivo por versão de zip da CVM, mais o `manifesto.csv`.
  Só acrescenta: um arquivo que já está lá nunca é trocado, e o manifesto novo precisa
  conter todas as linhas do anterior.
- Release `dados-produto`: a lista, a tabela de pontos e a avaliação mais recentes, que a
  interface publicada lê.

Cada zip recebido é conferido pelo SHA-256 do manifesto antes de ser usado.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import bronze

API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
TAG_BRONZE = "dados-bronze"
TAG_PRODUTO = "dados-produto"
SEPARADOR = "__"


class ErroArmazenamento(Exception):
    pass


def nome_ativo(relativo: str) -> str:
    """'dfp/2023/2024-04-01T000000Z_abc.zip' -> 'dfp__2023__2024-04-01T000000Z_abc.zip'."""
    return relativo.replace("/", SEPARADOR)


def caminho_relativo(ativo: str) -> str:
    return ativo.replace(SEPARADOR, "/")


@dataclass
class ReleaseGitHub:
    """Um release do GitHub usado como pasta de arquivos (só o necessário da API REST)."""

    repo: str
    tag: str
    token: str | None = None
    _release: dict | None = field(default=None, repr=False)

    def _pedir(self, url: str, metodo: str = "GET", dados: bytes | None = None,
               tipo: str = "application/json", aceitar: str = "application/vnd.github+json"):
        cab = {"Accept": aceitar, "User-Agent": "radar-credito", "X-GitHub-Api-Version": "2022-11-28"}
        if dados is not None:
            cab["Content-Type"] = tipo
        req = urllib.request.Request(url, data=dados, headers=cab, method=metodo)
        if self.token:
            # não segue no redirecionamento: o download do arquivo vai para outro servidor
            req.add_unredirected_header("Authorization", f"Bearer {self.token}")
        return urllib.request.urlopen(req, timeout=600)

    def _json(self, url: str, metodo: str = "GET", corpo: dict | None = None):
        dados = json.dumps(corpo).encode() if corpo is not None else None
        with self._pedir(url, metodo, dados) as r:
            texto = r.read()
        return json.loads(texto) if texto else None

    def release(self, criar: bool = False) -> dict | None:
        if self._release is None:
            try:
                self._release = self._json(f"{API}/repos/{self.repo}/releases/tags/{self.tag}")
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                if not criar:
                    return None
                self._release = self._json(f"{API}/repos/{self.repo}/releases", "POST", {
                    "tag_name": self.tag, "name": f"Dados: {self.tag}", "prerelease": True, "make_latest": "false",
                    "body": "Armazenamento do pipeline (ver src/radar/armazenamento.py). Não é uma versão do código.",
                })
        return self._release

    def ativos(self) -> dict[str, dict]:
        rel = self.release()
        if rel is None:
            return {}
        out, pagina = {}, 1
        while True:
            lote = self._json(f"{API}/repos/{self.repo}/releases/{rel['id']}/assets?per_page=100&page={pagina}")
            out.update({a["name"]: a for a in lote})
            if len(lote) < 100:
                return out
            pagina += 1

    def baixar(self, ativo: dict, destino: Path) -> None:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_suffix(destino.suffix + ".parcial")
        with self._pedir(ativo["url"], aceitar="application/octet-stream") as r, open(tmp, "wb") as f:
            while bloco := r.read(1 << 20):
                f.write(bloco)
        tmp.replace(destino)

    def enviar(self, origem: Path, nome: str, substituir: bool = False) -> None:
        rel = self.release(criar=True)
        existente = self.ativos().get(nome)
        if existente is not None:
            if not substituir:
                raise ErroArmazenamento(f"{nome} já existe em {self.tag} e não pode ser trocado")
            self._json(f"{API}/repos/{self.repo}/releases/assets/{existente['id']}", "DELETE")
        url = f"{UPLOADS}/repos/{self.repo}/releases/{rel['id']}/assets?name={urllib.parse.quote(nome)}"
        with self._pedir(url, "POST", origem.read_bytes(), tipo="application/octet-stream") as r:
            r.read()


def remoto(tag: str, repo: str | None = None, token: str | None = None) -> ReleaseGitHub:
    repo = repo or os.environ.get("RADAR_REPO") or os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        raise ErroArmazenamento("Informe o repositório (--repo dono/nome, RADAR_REPO ou GITHUB_REPOSITORY).")
    return ReleaseGitHub(repo, tag, token or os.environ.get("GITHUB_TOKEN"))


def _ler_manifesto(caminho: Path) -> pd.DataFrame:
    return pd.read_csv(caminho, dtype=str) if caminho.exists() else pd.DataFrame(columns=bronze.COLUNAS)


def unir_manifestos(local: pd.DataFrame, distante: pd.DataFrame) -> pd.DataFrame:
    """União dos dois manifestos. Um mesmo arquivo com hash diferente é erro: o bronze nunca reescreve."""
    juntos = pd.concat([distante.astype(str), local.astype(str)], ignore_index=True)
    conflito = juntos.groupby("arquivo").sha256.nunique()
    if (conflito > 1).any():
        raise ErroArmazenamento(f"hash diferente para o mesmo arquivo: {list(conflito[conflito > 1].index)}")
    juntos = juntos.drop_duplicates("arquivo")
    return juntos.sort_values(["conjunto", "ano", "baixado_em"]).reset_index(drop=True)[bronze.COLUNAS]


def receber_bronze(raiz: Path, rel: ReleaseGitHub, log=print) -> int:
    """Traz do release os zips que faltam no bronze local e une os manifestos. Devolve quantos vieram."""
    ativos = rel.ativos()
    raiz.mkdir(parents=True, exist_ok=True)
    if "manifesto.csv" not in ativos:
        log("  armazenamento vazio: nada a receber")
        return 0
    tmp = raiz / ".tmp" / "manifesto_remoto.csv"
    rel.baixar(ativos["manifesto.csv"], tmp)
    distante = _ler_manifesto(tmp)
    tmp.unlink()
    vieram = 0
    for linha in distante.itertuples():
        destino = raiz / linha.arquivo
        if destino.exists() and bronze.sha256(destino) == linha.sha256:
            continue
        nome = nome_ativo(linha.arquivo)
        if nome not in ativos:
            raise ErroArmazenamento(f"o manifesto cita {linha.arquivo}, que não está no release")
        rel.baixar(ativos[nome], destino)
        if bronze.sha256(destino) != linha.sha256:
            destino.unlink()
            raise ErroArmazenamento(f"{linha.arquivo}: SHA-256 não confere com o manifesto")
        vieram += 1
    unido = unir_manifestos(_ler_manifesto(raiz / "manifesto.csv"), distante)
    unido.to_csv(raiz / "manifesto.csv", index=False)
    log(f"  recebidos {vieram} arquivos; manifesto com {len(unido)} versões")
    return vieram


def enviar_bronze(raiz: Path, rel: ReleaseGitHub, log=print) -> int:
    """Envia ao release os zips que ainda não estão lá e depois o manifesto. Devolve quantos foram."""
    local = _ler_manifesto(raiz / "manifesto.csv")
    ativos = rel.ativos()
    if "manifesto.csv" in ativos:
        tmp = raiz / ".tmp" / "manifesto_remoto.csv"
        rel.baixar(ativos["manifesto.csv"], tmp)
        distante = _ler_manifesto(tmp)
        tmp.unlink()
        faltam = set(distante.arquivo) - set(local.arquivo)
        if faltam:
            raise ErroArmazenamento(f"o manifesto local perdeu {len(faltam)} versões do remoto; rode `receber` antes")
        unir_manifestos(local, distante)   # confere que nenhum hash mudou
    foram = 0
    for linha in local.itertuples():
        nome = nome_ativo(linha.arquivo)
        if nome in ativos:
            continue
        rel.enviar(raiz / linha.arquivo, nome)
        foram += 1
    rel.enviar(raiz / "manifesto.csv", "manifesto.csv", substituir=True)
    log(f"  enviados {foram} arquivos novos; manifesto com {len(local)} versões")
    return foram


ARQUIVOS_PRODUTO = ("lista_*.parquet", "tabela_pontos_*.csv", "historico.parquet", "avaliacao.json")


def enviar_produto(pasta: Path, rel: ReleaseGitHub, log=print) -> int:
    arquivos = sorted({a for padrao in ARQUIVOS_PRODUTO for a in pasta.glob(padrao)})
    for a in arquivos:
        rel.enviar(a, a.name, substituir=True)
    log(f"  produto: {len(arquivos)} arquivos enviados")
    return len(arquivos)


def receber_produto(pasta: Path, rel: ReleaseGitHub) -> int:
    ativos = rel.ativos()
    for nome, ativo in ativos.items():
        rel.baixar(ativo, pasta / nome)
    return len(ativos)
