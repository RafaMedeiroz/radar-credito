"""Scorecard de crédito: faixas, peso de cada faixa (WOE) e regressão logística.

Por que assim:
- Faixas (quartis do treino) são fáceis de explicar e não se assustam com valores extremos.
- Faixas vizinhas são unidas até o risco andar numa só direção, e essa direção é fixada pela
  análise de crédito, não pelo treino (DIRECAO): mais dívida, menos caixa, menos lucro,
  menos liquidez, empresa menor, prejuízo e alerta do auditor sempre somam risco. Se o
  treino contradiz a direção, as faixas se juntam numa só e o indicador não dá pontos.
- WOE = log(% dos que pediram recuperação na faixa / % dos que não pediram): o histórico vira número.
- A regressão logística decide quanto cada indicador vale, sem contar duas vezes o mesmo sinal.
  Indicador com coeficiente de sinal trocado sai e o ajuste é refeito.
- Pontos: escala relativa (PDO 20: 20 pontos a mais = chance de pedido 2x maior). Em cada
  indicador, a faixa mais segura vale 0. Não é probabilidade calibrada.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from .gold import BINARIAS, CONTINUAS

PDO = 20

# +1: valor maior = mais risco; -1: valor maior = menos risco.
DIRECAO = {"liab": 1, "debt": 1, "liq": -1, "cash": -1, "roa": -1, "cov": -1, "size": -1,
           "negpl": 1, "loss": 1, "gc": 1, "nonclean": 1}


def regressao_logistica(C: float = 0.5) -> LogisticRegression:
    """Logística com peso igual para as classes. A partir do scikit-learn 1.10, a força é alpha = 1/C."""
    return LogisticRegression(alpha=1 / C, class_weight="balanced", max_iter=2000)


NOMES = {
    "liab": ("Dívidas e obrigações / ativo", "pct"),
    "debt": ("Empréstimos e financiamentos / ativo", "pct"),
    "liq": ("Liquidez corrente (ativo circ. / passivo circ.)", "x"),
    "cash": ("Caixa / ativo", "pct"),
    "roa": ("Lucro líquido / ativo", "pct"),
    "cov": ("Cobertura de juros (EBIT / despesa financeira)", "x"),
    "size": ("Tamanho (ativo total)", "rs"),
    "negpl": ("Patrimônio líquido negativo", "bin"),
    "loss": ("Prejuízo no ano", "bin"),
    "gc": ("Auditor alerta risco de continuidade", "bin"),
    "nonclean": ("Opinião do auditor com ressalva ou modificada", "bin"),
}


def formatar(var: str, v: float) -> str:
    tipo = NOMES[var][1]
    if pd.isna(v):
        return "—"
    if tipo == "pct":
        return f"{100 * v:.1f}%".replace(".", ",")
    if tipo == "x":
        return f"{v:.2f}".replace(".", ",")
    if tipo == "rs":
        r = 10 ** v
        return f"R$ {r / 1e9:.1f} bi".replace(".", ",") if r >= 1e9 else f"R$ {r / 1e6:.0f} mi"
    return "sim" if v >= 0.5 else "não"


class Scorecard:
    def __init__(self, continuas=CONTINUAS, binarias=BINARIAS, pdo: float = PDO, C: float = 0.5,
                 direcao: dict[str, int] | None = None):
        self.continuas, self.binarias, self.pdo, self.C = list(continuas), list(binarias), pdo, C
        self.direcao = {**DIRECAO, **(direcao or {})}

    # ---------- ajuste ----------
    def fit(self, treino: pd.DataFrame) -> Scorecard:
        self.cortes, self.woe = {}, {}
        y = treino.y.values
        positivos, negativos = y.sum(), (1 - y).sum()
        for c in self.continuas + self.binarias:
            if c in self.continuas:
                self.cortes[c] = self._cortes_monotonos(treino[c].values, y, self.direcao[c])
            faixas = self._faixa(treino, c)
            t = pd.crosstab(faixas, treino.y).reindex(columns=[0, 1], fill_value=0)
            woe = np.log(((t[1] + .5) / (positivos + .5)) / ((t[0] + .5) / (negativos + .5))).to_dict()
            if c in self.binarias and self._contradiz(woe, self.direcao[c]):
                woe = dict.fromkeys(woe, 0.0)      # treino contra a direção econômica: sem pontos
            self.woe[c] = woe
        self.vars = self.continuas + self.binarias
        while True:
            lr = regressao_logistica(self.C).fit(self._matriz(treino), y)
            co = lr.coef_[0]
            if (co > 0).all() or len(self.vars) == 1:
                break
            pior = self.vars[int(np.argmin(co))]
            self.vars = [v for v in self.vars if v != pior]
        self.coef, self.intercepto = co.copy(), float(lr.intercept_[0])
        fator = self.pdo / np.log(2)
        self._min = np.array([min(self.woe[v][k] * co_ for k in self.woe[v])
                              for v, co_ in zip(self.vars, self.coef, strict=True)]) * fator
        return self

    @staticmethod
    def _contradiz(woe: dict, direcao: int) -> bool:
        """Para um indicador sim/não: o 'sim' pesa menos risco que o 'não', contra a direção fixada?"""
        sim = [w for k, w in woe.items() if float(k) >= 0.5]
        nao = [w for k, w in woe.items() if float(k) < 0.5]
        return bool(sim and nao) and direcao * (max(sim) - min(nao)) < 0

    @staticmethod
    def _cortes_monotonos(x: np.ndarray, y: np.ndarray, sinal: int = 1) -> np.ndarray:
        """Quartis do treino, unindo faixas vizinhas até a taxa andar na direção `sinal`."""
        cortes = list(np.unique(np.nanquantile(x, [.25, .5, .75])))
        while cortes:
            b = np.searchsorted(cortes, x, side="right")
            r = pd.Series(y).groupby(b).agg(["sum", "size"])
            taxa = (r["sum"] + .5) / (r["size"] + 1)
            quebras = [i for i in range(len(taxa) - 1) if sinal * (taxa.iloc[i + 1] - taxa.iloc[i]) < 0]
            if not quebras:
                break
            del cortes[quebras[0]]
        return np.array(cortes)

    # ---------- uso ----------
    def _faixa(self, d: pd.DataFrame, c: str) -> pd.Series:
        v = d[c]
        if c in self.continuas:
            b = np.searchsorted(self.cortes[c], v.values, side="right").astype(object)
        else:
            b = v.values.astype(object)
        return pd.Series(b, index=d.index).astype(str)

    def _matriz(self, d: pd.DataFrame) -> np.ndarray:
        return np.column_stack([self._faixa(d, c).map(self.woe[c]).fillna(0).values for c in self.vars])

    def pontos(self, d: pd.DataFrame) -> pd.DataFrame:
        """Pontos por indicador (faixa mais segura = 0)."""
        p = self._matriz(d) * self.coef * (self.pdo / np.log(2)) - self._min
        return pd.DataFrame(p, columns=self.vars, index=d.index)

    def score(self, d: pd.DataFrame) -> pd.Series:
        return self.pontos(d).sum(axis=1)

    def rotulo_faixa(self, c: str, k: str) -> str:
        if c not in self.continuas:
            return "sim" if float(k) >= 0.5 else "não"
        e, i = self.cortes[c], int(k)
        f = lambda v: formatar(c, v)  # noqa: E731
        if len(e) == 0:
            return "todas"
        if i == 0:
            return f"abaixo de {f(e[0])}"
        if i == len(e):
            return f"{f(e[-1])} ou mais"
        return f"de {f(e[i - 1])} a {f(e[i])}"

    def tabela(self) -> pd.DataFrame:
        fator, linhas = self.pdo / np.log(2), []
        for j, c in enumerate(self.vars):
            for k, w in sorted(self.woe[c].items(), key=lambda kv: float(kv[0])):
                linhas.append({"indicador": c, "nome": NOMES[c][0], "faixa": self.rotulo_faixa(c, k),
                               "pontos": round(w * self.coef[j] * fator - self._min[j])})
        return pd.DataFrame(linhas)

    def motivos(self, d: pd.DataFrame, valores: pd.DataFrame | None = None, n: int = 3) -> pd.Series:
        """Os n indicadores que mais somaram pontos, em texto (valores originais, se dados)."""
        p, valores = self.pontos(d), d if valores is None else valores
        out = []
        for idx, linha in p.iterrows():
            top = linha[linha >= 1].sort_values(ascending=False).head(n)
            out.append("; ".join(f"{NOMES[c][0]}: {formatar(c, valores.at[idx, c])} (+{round(v)})"
                                 for c, v in top.items()))
        return pd.Series(out, index=d.index)

    # ---------- modelo congelado ----------
    def para_dict(self) -> dict:
        """Tudo o que o modelo precisa para pontuar, em tipos simples (JSON)."""
        return {"pdo": self.pdo, "C": self.C, "continuas": self.continuas, "binarias": self.binarias,
                "direcao": self.direcao, "vars": self.vars, "coef": [float(c) for c in self.coef],
                "intercepto": self.intercepto, "minimo": [float(m) for m in self._min],
                "cortes": {c: [float(v) for v in e] for c, e in self.cortes.items()},
                "woe": {c: {str(k): float(w) for k, w in ws.items()} for c, ws in self.woe.items()}}

    @classmethod
    def de_dict(cls, d: dict) -> Scorecard:
        sc = cls(d["continuas"], d["binarias"], d["pdo"], d["C"], d["direcao"])
        sc.vars, sc.coef, sc.intercepto = list(d["vars"]), np.array(d["coef"]), d["intercepto"]
        sc._min = np.array(d["minimo"])
        sc.cortes = {c: np.array(e) for c, e in d["cortes"].items()}
        sc.woe = {c: dict(ws) for c, ws in d["woe"].items()}
        return sc

    def salvar(self, caminho: Path) -> None:
        Path(caminho).write_text(json.dumps(self.para_dict(), indent=1, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def carregar(cls, caminho: Path) -> Scorecard:
        return cls.de_dict(json.loads(Path(caminho).read_text(encoding="utf-8")))
