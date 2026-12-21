"""Camada silver: lê do bronze a versão certa de cada arquivo e grava tabelas limpas.

Qual versão:
- Balanços (DFP) do ano A: o zip que era o mais recente em 30 de abril de A+1, a data da
  decisão que usa esse balanço. Assim o número é o que era público na data, mesmo que a
  empresa tenha revisado o balanço depois. Se o bronze não tem nenhum download até essa
  data (anos anteriores ao início do bronze), usa a versão mais recente, e a camada gold
  apaga os indicadores de quem revisou depois da data.
- Comunicados (IPE): a versão mais recente. Eles só servem para datar os pedidos de
  recuperação, que são o alvo, e o alvo pode olhar para depois da decisão.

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


def _sem_duplicadas(x: pd.DataFrame, ano: int) -> tuple[pd.DataFrame, int]:
    """Uma linha por empresa e conta, com critério explícito.

    Prefere a versão mais nova do documento e, na DRE, o período de 12 meses (início em
    1º de janeiro). Empates que sobram ficam na ordem do arquivo.
    """
    x = x.assign(_versao=pd.to_numeric(x.VERSAO, errors="coerce").fillna(0),
                 _doze_meses=(x.DT_INI_EXERC == f"{ano}-01-01") if "DT_INI_EXERC" in x else True)
    x = x.sort_values(["CNPJ_CIA", "CD_CONTA", "_doze_meses", "_versao"], ascending=[True, True, False, False],
                      kind="stable")
    dup = x.duplicated(["CNPJ_CIA", "CD_CONTA"])
    return x[~dup].drop(columns=["_versao", "_doze_meses"]), int(dup.sum())


def ler_dfp(arquivo: Path, ano: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, int]:
    """Lê um zip da DFP: versões entregues, contas usadas nos indicadores e pareceres do auditor."""
    fim = f"{ano}-12-31"
    with zipfile.ZipFile(arquivo) as zf:
        idx = _csv(zf, f"dfp_cia_aberta_{ano}.csv", ["CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "DT_RECEB"])
        idx = idx[idx.DT_REFER == fim]
        versoes = pd.DataFrame({"cnpj": idx.CNPJ_CIA, "ano_ref": ano, "versao": idx.VERSAO.astype(int),
                                "entregue_em": idx.DT_RECEB, "nome": idx.DENOM_CIA}).drop_duplicates(["cnpj", "versao"])

        partes, duplicadas = [], 0
        base = ["CNPJ_CIA", "DT_REFER", "VERSAO", "ORDEM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA", "ESCALA_MOEDA"]
        for dem in ("BPA", "BPP", "DRE"):
            cols = base + (["DT_INI_EXERC"] if dem == "DRE" else [])
            con = _csv(zf, f"dfp_cia_aberta_{dem}_con_{ano}.csv", cols)
            ind = _csv(zf, f"dfp_cia_aberta_{dem}_ind_{ano}.csv", cols)
            con = con[(con.ORDEM_EXERC == "ÚLTIMO") & (con.DT_REFER == fim)].assign(consolidado=True)
            ind = ind[(ind.ORDEM_EXERC == "ÚLTIMO") & (ind.DT_REFER == fim)].assign(consolidado=False)
            x = pd.concat([con, ind[~ind.CNPJ_CIA.isin(con.CNPJ_CIA)]])   # consolidado quando houver
            x, dup = _sem_duplicadas(x[x.CD_CONTA.isin(CONTAS)], ano)
            duplicadas += dup
            partes.append(x.assign(demonstracao=dem))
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
            "incerteza_continuidade": texto.str.replace(r"\s+", " ", regex=True)
                                           .str.contains(CONTINUIDADE, regex=True).values,
        })
    return versoes, contas.reset_index(drop=True), pareceres, duplicadas


def ler_ipe(arquivo: Path, ano: int) -> pd.DataFrame:
    """Lê um zip do IPE: empresa, categoria, assunto e data de entrega de cada comunicado."""
    with zipfile.ZipFile(arquivo) as zf:
        cols = ["CNPJ_Companhia", "Nome_Companhia", "Categoria", "Assunto", "Data_Entrega"]
        x = _csv(zf, f"ipe_cia_aberta_{ano}.csv", cols)
    return pd.DataFrame({"cnpj": x.CNPJ_Companhia, "nome": x.Nome_Companhia, "categoria": x.Categoria,
                         "assunto": x.Assunto.fillna(""), "data_entrega": x.Data_Entrega})


def escolher_dfp(raiz_bronze: Path, ate: str | None = None) -> list[dict]:
    """Para cada ano da DFP, o zip a ler: o de 30/abr do ano seguinte, se existir no bronze.

    `ate` simula rodar o pipeline numa data passada: nada baixado depois dela é usado.
    """
    escolhas = []
    for ano, atual, sha_atual in bronze.mais_recentes(raiz_bronze, "dfp", ate):
        decisao = config.data_decisao(ano + 1)
        limite = ate if ate and bronze.instante(ate) < bronze.instante(decisao) else decisao
        achado = bronze.na_data(raiz_bronze, "dfp", ano, limite)
        if achado:
            arq, sha, baixado = achado
            escolhas.append({"ano": ano, "arquivo": arq, "sha256": sha, "baixado_em": baixado, "modo": "na_data"})
        else:
            todas = bronze.versoes(raiz_bronze, "dfp", ate)
            baixado = todas[todas.ano == ano].baixado_em.iloc[-1]
            escolhas.append({"ano": ano, "arquivo": atual, "sha256": sha_atual, "baixado_em": baixado,
                             "modo": "mais_recente"})
    return escolhas


def construir(raiz: Path | None = None, ate: str | None = None, log=print) -> dict[str, pd.DataFrame]:
    p = config.pastas(raiz)
    p["silver"].mkdir(parents=True, exist_ok=True)
    linhagem, versoes, contas, pareceres, comunicados = [], [], [], [], []
    for e in escolher_dfp(p["bronze"], ate):
        v, c, pa, dup = ler_dfp(e["arquivo"], e["ano"])
        versoes.append(v)
        contas.append(c)
        pareceres.append(pa)
        linhagem.append({"conjunto": "dfp", "ano": e["ano"], "arquivo_bronze": e["arquivo"].name,
                         "sha256": e["sha256"], "baixado_em": e["baixado_em"], "modo": e["modo"],
                         "linhas": len(c), "duplicadas_descartadas": dup})
        modo = "como era em 30/abr" if e["modo"] == "na_data" else "versão mais recente"
        log(f"  dfp {e['ano']} ({modo}): {v.cnpj.nunique()} empresas, {len(c)} contas, {dup} duplicadas descartadas")
    for ano, arq, sha in bronze.mais_recentes(p["bronze"], "ipe", ate):
        i = ler_ipe(arq, ano)
        comunicados.append(i)
        linhagem.append({"conjunto": "ipe", "ano": ano, "arquivo_bronze": arq.name, "sha256": sha,
                         "baixado_em": arq.name.split("_")[0], "modo": "mais_recente",
                         "linhas": len(i), "duplicadas_descartadas": 0})
        log(f"  ipe {ano}: {len(i)} comunicados")
    if not versoes or not comunicados:
        raise SystemExit("Bronze vazio: rode antes `python -m radar baixar` (ou `--importar PASTA`).")
    t = {"dfp_versoes": pd.concat(versoes, ignore_index=True), "dfp_contas": pd.concat(contas, ignore_index=True),
         "dfp_pareceres": pd.concat(pareceres, ignore_index=True), "ipe": pd.concat(comunicados, ignore_index=True)}
    for nome, df in t.items():
        df.to_parquet(p["silver"] / f"{nome}.parquet", index=False)
    pd.DataFrame(linhagem).to_csv(p["silver"] / "linhagem.csv", index=False)
    return t


def ler(raiz: Path | None = None) -> dict[str, pd.DataFrame]:
    s = config.pastas(raiz)["silver"]
    return {n: pd.read_parquet(s / f"{n}.parquet") for n in ("dfp_versoes", "dfp_contas", "dfp_pareceres", "ipe")}
