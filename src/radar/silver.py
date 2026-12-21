"""Camada silver: lê o arquivo mais recente de cada ano no bronze e grava tabelas limpas.

Tabelas:
- dfp_versoes: cada versão de balanço anual entregue, com a data de entrega (o "vale desde").
- dfp_contas: as contas usadas nos indicadores, uma linha por empresa, ano e conta.
- dfp_pareceres: tipo de opinião do auditor e alerta de continuidade.
- ipe: comunicados (categoria, assunto, data de entrega).
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import pandas as pd

from . import bronze, config

CONTAS = ["1", "1.01", "1.01.01", "2", "2.01", "2.01.04", "2.02.01", "2.03", "2.03.04", "2.03.05",
          "3.01", "3.05", "3.06.02", "3.11"]
CONTINUIDADE = (r"(?i)incerteza (?:relevante|significativa) (?:relacionada|relativa) (?:com|à|a) (?:a )?"
                r"continuidade operacional")


def _csv(zf: zipfile.ZipFile, nome: str, cols: list[str]) -> pd.DataFrame:
    with zf.open(nome) as f:
        return pd.read_csv(f, sep=";", encoding="latin1", dtype=str, usecols=cols)


def ler_dfp(arquivo: Path, ano: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, int]:
    fim = f"{ano}-12-31"
    with zipfile.ZipFile(arquivo) as zf:
        idx = _csv(zf, f"dfp_cia_aberta_{ano}.csv", ["CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "DT_RECEB"])
        idx = idx[idx.DT_REFER == fim]
        versoes = pd.DataFrame({"cnpj": idx.CNPJ_CIA, "ano_ref": ano, "versao": idx.VERSAO.astype(int),
                                "entregue_em": idx.DT_RECEB, "nome": idx.DENOM_CIA}).drop_duplicates(["cnpj", "versao"])

        partes, duplicadas = [], 0
        cols = ["CNPJ_CIA", "DT_REFER", "ORDEM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA", "ESCALA_MOEDA"]
        for dem in ("BPA", "BPP", "DRE"):
            con = _csv(zf, f"dfp_cia_aberta_{dem}_con_{ano}.csv", cols)
            ind = _csv(zf, f"dfp_cia_aberta_{dem}_ind_{ano}.csv", cols)
            con = con[(con.ORDEM_EXERC == "ÚLTIMO") & (con.DT_REFER == fim)].assign(consolidado=True)
            ind = ind[(ind.ORDEM_EXERC == "ÚLTIMO") & (ind.DT_REFER == fim)].assign(consolidado=False)
            x = pd.concat([con, ind[~ind.CNPJ_CIA.isin(con.CNPJ_CIA)]])   # consolidado quando houver
            x = x[x.CD_CONTA.isin(CONTAS)]
            dup = x.duplicated(["CNPJ_CIA", "CD_CONTA"])
            duplicadas += int(dup.sum())
            partes.append(x[~dup].assign(demonstracao=dem))
        x = pd.concat(partes)
        contas = pd.DataFrame({"cnpj": x.CNPJ_CIA, "ano_ref": ano, "demonstracao": x.demonstracao,
                               "cd_conta": x.CD_CONTA, "ds_conta": x.DS_CONTA, "valor": x.VL_CONTA.astype(float),
                               "escala": x.ESCALA_MOEDA, "consolidado": x.consolidado})

        par = _csv(zf, f"dfp_cia_aberta_parecer_{ano}.csv",
                   ["CNPJ_CIA", "DT_REFER", "TP_RELAT_AUD", "TP_PARECER_DECL", "TXT_PARECER_DECL"])
        par = par[(par.DT_REFER == fim) & (par.TP_PARECER_DECL == "Relatório do Auditor Independente")]
        texto = par.groupby("CNPJ_CIA").TXT_PARECER_DECL.agg(lambda s: " ".join(s.fillna("")))
        tipo = par.dropna(subset=["TP_RELAT_AUD"]).groupby("CNPJ_CIA").TP_RELAT_AUD.first()
        pareceres = pd.DataFrame({
            "cnpj": texto.index, "ano_ref": ano, "tipo_relatorio": tipo.reindex(texto.index).values,
            "incerteza_continuidade": texto.str.replace(r"\s+", " ", regex=True).str.contains(CONTINUIDADE, regex=True).values,
        })
    return versoes, contas.reset_index(drop=True), pareceres, duplicadas


def ler_ipe(arquivo: Path, ano: int) -> pd.DataFrame:
    with zipfile.ZipFile(arquivo) as zf:
        x = _csv(zf, f"ipe_cia_aberta_{ano}.csv", ["CNPJ_Companhia", "Nome_Companhia", "Categoria", "Assunto", "Data_Entrega"])
    return pd.DataFrame({"cnpj": x.CNPJ_Companhia, "nome": x.Nome_Companhia, "categoria": x.Categoria,
                         "assunto": x.Assunto.fillna(""), "data_entrega": x.Data_Entrega})


def construir(raiz: Path | None = None, ate: str | None = None, log=print) -> dict[str, pd.DataFrame]:
    p = config.pastas(raiz)
    p["silver"].mkdir(parents=True, exist_ok=True)
    linhagem, V, C, P, I = [], [], [], [], []
    for ano, arq, sha in bronze.mais_recentes(p["bronze"], "dfp", ate):
        v, c, pa, dup = ler_dfp(arq, ano)
        V.append(v); C.append(c); P.append(pa)
        linhagem.append({"conjunto": "dfp", "ano": ano, "arquivo_bronze": arq.name, "sha256": sha,
                         "linhas": len(c), "duplicadas_descartadas": dup})
        log(f"  dfp {ano}: {v.cnpj.nunique()} empresas, {len(c)} contas, {dup} duplicadas descartadas")
    for ano, arq, sha in bronze.mais_recentes(p["bronze"], "ipe", ate):
        i = ler_ipe(arq, ano)
        I.append(i)
        linhagem.append({"conjunto": "ipe", "ano": ano, "arquivo_bronze": arq.name, "sha256": sha,
                         "linhas": len(i), "duplicadas_descartadas": 0})
        log(f"  ipe {ano}: {len(i)} comunicados")
    if not V or not I:
        raise SystemExit("Bronze vazio: rode antes `python -m radar baixar` (ou `--importar PASTA`).")
    t = {"dfp_versoes": pd.concat(V, ignore_index=True), "dfp_contas": pd.concat(C, ignore_index=True),
         "dfp_pareceres": pd.concat(P, ignore_index=True), "ipe": pd.concat(I, ignore_index=True)}
    for nome, df in t.items():
        df.to_parquet(p["silver"] / f"{nome}.parquet", index=False)
    pd.DataFrame(linhagem).to_csv(p["silver"] / "linhagem.csv", index=False)
    return t


def ler(raiz: Path | None = None) -> dict[str, pd.DataFrame]:
    s = config.pastas(raiz)["silver"]
    return {n: pd.read_parquet(s / f"{n}.parquet") for n in ("dfp_versoes", "dfp_contas", "dfp_pareceres", "ipe")}
