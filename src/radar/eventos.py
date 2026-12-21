"""Regra do evento: quando uma empresa pediu recuperação judicial ou extrajudicial.

A Res. CMN 4.966 (art. 3º, § 2º, III) trata o pedido de recuperação como indício de ativo
problemático (estágio 3). O alvo é o INÍCIO de um processo novo, lido nos comunicados (IPE):

Sinal = documento na categoria de recuperação/falência, OU fato relevante sobre pedido de
recuperação/falência confirmado (por documento da categoria, ou por comunicado da empresa já
com "em recuperação" no nome, entre 7 dias antes e 6 meses depois), OU Chapter 11 aprovado em
assembleia ou reunião da própria empresa (sem controladas, Inc, LLC).

Início = sinal que não é de rotina e que não tem outro sinal que não seja de rotina nos 5
anos anteriores. Os sinais de rotina (aditivos, editais, relatórios mensais) não iniciam
processo e também não contam como "sinal anterior": assim, um processo novo cujo primeiro
documento tem título de rotina não desaparece. O filtro de rotina não vale para o Chapter 11,
que por definição vem de assembleias e reuniões.

Uma empresa com qualquer sinal nos 5 anos antes da decisão, inclusive de rotina, fica fora
do painel (ver gold.py): ela já está em crise.
"""
from __future__ import annotations

import pandas as pd

from . import config

CATEGORIA = r"Recuperação Judicial|Falência"
FATO_PEDIDO = (r"(?i)(?:pedido|ajuiz|requer|deferi|protocol|ingress|ajuíz).{0,40}"
               r"(?:recupera[çc][ãa]o (?:judicial|extrajudicial)|fal[êe]ncia)")
ROTINA = (r"(?i)aditiv|aditament|encerramento|edital|monitoramento|relat[óo]rio|assembl|AGC|UPI|manifesta"
          r"|desist|cumprimento")
TERCEIRO = r"(?i)\b(?:Inc|LLC|Ltd|subsidi|controlad)"
NOME_EM_RECUPERACAO = r"(?i)RECUPERA|FAL[ÊE]NCIA"
CONFIRMA_ANTES, CONFIRMA_DEPOIS = 7, 183   # dias em torno do fato relevante


def _confirmados(fatos: pd.DataFrame, evidencias: pd.DataFrame) -> pd.Series:
    """True para o fato relevante que tem alguma evidência da mesma empresa na janela de confirmação.

    A janela olha no máximo 6 meses à frente do fato. O nome da empresa usado é o que
    aparece nos comunicados dessa janela, não o nome de hoje.
    """
    m = fatos[["cnpj", "data"]].reset_index().merge(evidencias.rename(columns={"data": "dc"}), on="cnpj")
    dias = (pd.to_datetime(m.dc) - pd.to_datetime(m.data)).dt.days
    ok = set(m.loc[(dias >= -CONFIRMA_ANTES) & (dias <= CONFIRMA_DEPOIS), "index"])
    return pd.Series(fatos.index.isin(ok), index=fatos.index)


def sinais_e_inicios(ipe: pd.DataFrame, carencia_dias: int = config.CARENCIA_DIAS) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Todos os sinais de recuperação e, entre eles, os inícios de processo novo."""
    d = ipe[["cnpj", "nome", "categoria", "assunto", "data_entrega"]].rename(columns={"data_entrega": "data"})

    cat = d[d.categoria.str.contains(CATEGORIA, na=False, regex=True)].assign(tipo="categoria")
    fr = d[(d.categoria == "Fato Relevante") & d.assunto.str.contains(FATO_PEDIDO, regex=True)]
    nome_rj = d[d.nome.fillna("").str.contains(NOME_EM_RECUPERACAO, regex=True)]
    evidencias = pd.concat([cat[["cnpj", "data"]], nome_rj[["cnpj", "data"]]], ignore_index=True)
    fr = fr[_confirmados(fr, evidencias)].assign(tipo="fato relevante")
    ch11 = d[d.categoria.isin(["Assembleia", "Reunião da Administração"])
             & d.assunto.str.contains(r"(?i)chapter 11", regex=True)
             & ~d.assunto.str.contains(TERCEIRO, regex=True)].assign(tipo="chapter 11")

    sinais = pd.concat([cat, fr, ch11]).sort_values(["cnpj", "data"], kind="stable").reset_index(drop=True)
    sinais["rotina"] = sinais.assunto.str.contains(ROTINA, regex=True) & (sinais.tipo != "chapter 11")
    fortes = sinais[~sinais.rotina]
    anterior = pd.to_datetime(fortes.groupby("cnpj").data.shift())
    intervalo = (pd.to_datetime(fortes.data) - anterior).dt.days
    inicios = fortes[anterior.isna() | (intervalo > carencia_dias)].reset_index(drop=True)
    return sinais, inicios
