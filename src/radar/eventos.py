"""Regra do evento: quando uma empresa pediu recuperação judicial ou extrajudicial.

A Res. CMN 4.966 (art. 3º, § 2º, III) trata o pedido de recuperação como indício de ativo
problemático (estágio 3). O alvo é o INÍCIO de um processo novo, lido nos comunicados (IPE):

Sinal = documento na categoria de recuperação/falência, OU fato relevante sobre pedido de
recuperação/falência confirmado (por documento da categoria entre 7 dias antes e 6 meses
depois, ou pelo nome atual da empresa), OU Chapter 11 aprovado em assembleia ou reunião da
própria empresa (sem controladas, Inc, LLC).

Início = primeiro sinal sem outro sinal nos 5 anos anteriores, com título que não seja de rotina.
"""
from __future__ import annotations

import re

import pandas as pd

from . import config

CATEGORIA = r"Recuperação Judicial|Falência"
FATO_PEDIDO = (r"(?i)(?:pedido|ajuiz|requer|deferi|protocol|ingress|ajuíz).{0,40}"
               r"(?:recupera[çc][ãa]o (?:judicial|extrajudicial)|fal[êe]ncia)")
ROTINA = r"(?i)aditiv|aditament|encerramento|edital|monitoramento|relat[óo]rio|assembl|AGC|UPI|manifesta|desist|cumprimento"
TERCEIRO = r"(?i)\b(?:Inc|LLC|Ltd|subsidi|controlad)"


def sinais_e_inicios(ipe: pd.DataFrame, carencia_dias: int = config.CARENCIA_DIAS) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = ipe[["cnpj", "nome", "categoria", "assunto", "data_entrega"]].rename(columns={"data_entrega": "data"})
    nome_atual = d.sort_values("data").groupby("cnpj").nome.last()

    cat = d[d.categoria.str.contains(CATEGORIA, na=False, regex=True)].assign(tipo="categoria")
    fr = d[(d.categoria == "Fato Relevante") & d.assunto.str.contains(FATO_PEDIDO, regex=True)].copy()
    m = fr[["cnpj", "data"]].merge(cat[["cnpj", "data"]].rename(columns={"data": "dc"}), on="cnpj")
    dias = (pd.to_datetime(m.dc) - pd.to_datetime(m.data)).dt.days
    confirmados = set(map(tuple, m[(dias >= -7) & (dias <= 183)][["cnpj", "data"]].values))
    ok = [(c, dt) in confirmados or bool(re.search("RECUPERA|FAL[ÊE]NCIA", str(nome_atual.get(c, ""))))
          for c, dt in zip(fr.cnpj, fr.data)]
    fr = fr[pd.Series(ok, index=fr.index, dtype=bool)].assign(tipo="fato relevante")
    ch11 = d[d.categoria.isin(["Assembleia", "Reunião da Administração"])
             & d.assunto.str.contains(r"(?i)chapter 11", regex=True)
             & ~d.assunto.str.contains(TERCEIRO, regex=True)].assign(tipo="chapter 11")

    sinais = pd.concat([cat, fr, ch11]).sort_values(["cnpj", "data"]).reset_index(drop=True)
    anterior = pd.to_datetime(sinais.groupby("cnpj").data.shift())
    intervalo = (pd.to_datetime(sinais.data) - anterior).dt.days
    novo = (anterior.isna() | (intervalo > carencia_dias)) & ~sinais.assunto.str.contains(ROTINA, regex=True)
    inicios = sinais[novo].reset_index(drop=True)
    return sinais, inicios
