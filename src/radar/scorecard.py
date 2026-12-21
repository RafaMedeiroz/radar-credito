"""Scorecard de crédito: faixas, peso de cada faixa (WOE) e regressão logística.

Por que assim:
- Faixas (quartis do treino) são fáceis de explicar e não se assustam com valores extremos.
- Faixas vizinhas são unidas até o risco subir (ou cair) numa só direção: "mais dívida, mais
  pontos" sempre, sem degraus que contradizem o bom senso.
- WOE = log(% dos que pediram recuperação na faixa / % dos que não pediram): o histórico vira número.
- A regressão logística decide quanto cada indicador vale, sem contar duas vezes o mesmo sinal.
  Indicador com coeficiente de sinal trocado sai e o ajuste é refeito.
- Pontos: escala relativa (PDO 20: 20 pontos a mais = chance de pedido 2x maior). Em cada
  indicador, a faixa mais segura vale 0. Não é probabilidade calibrada.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from .gold import BINARIAS, CONTINUAS

PDO = 20


def regressao_logistica(C: float = 0.5) -> LogisticRegression:
    """Logística com peso igual para as classes. O scikit-learn 1.10 trocou C por alpha = 1/C."""
    import inspect
    if "alpha" in inspect.signature(LogisticRegression).parameters:
        return LogisticRegression(alpha=1 / C, class_weight="balanced", max_iter=2000)
    return LogisticRegression(C=C, class_weight="balanced", max_iter=2000)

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
    def __init__(self, continuas=CONTINUAS, binarias=BINARIAS, pdo: float = PDO, C: float = 0.5):
        self.continuas, self.binarias, self.pdo, self.C = list(continuas), list(binarias), pdo, C

    # ---------- ajuste ----------
    def fit(self, tr: pd.DataFrame) -> "Scorecard":
        self.cortes, self.woe = {}, {}
        y = tr.y.values
        P, N = y.sum(), (1 - y).sum()
        for c in self.continuas + self.binarias:
            if c in self.continuas:
                self.cortes[c] = self._cortes_monotonos(tr[c].values, y)
            b = self._faixa(tr, c)
            t = pd.crosstab(b, tr.y).reindex(columns=[0, 1], fill_value=0)
            self.woe[c] = np.log(((t[1] + .5) / (P + .5)) / ((t[0] + .5) / (N + .5))).to_dict()
        self.vars = self.continuas + self.binarias
        while True:
            self.lr = regressao_logistica(self.C).fit(self._matriz(tr), y)
            co = self.lr.coef_[0]
            if (co > 0).all() or len(self.vars) == 1:
                break
            pior = self.vars[int(np.argmin(co))]
            self.vars = [v for v in self.vars if v != pior]
        fator = self.pdo / np.log(2)
        self._min = np.array([min(self.woe[v][k] * co_ for k in self.woe[v])
                              for v, co_ in zip(self.vars, self.lr.coef_[0])]) * fator
        return self

    @staticmethod
    def _cortes_monotonos(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        cortes = list(np.unique(np.nanquantile(x, [.25, .5, .75])))
        rho = pd.Series(x).corr(pd.Series(y), method="spearman")
        sinal = np.sign(rho) if rho and not np.isnan(rho) else 1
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
        p = self._matriz(d) * self.lr.coef_[0] * (self.pdo / np.log(2)) - self._min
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
                               "pontos": int(round(w * self.lr.coef_[0][j] * fator - self._min[j]))})
        return pd.DataFrame(linhas)

    def motivos(self, d: pd.DataFrame, valores: pd.DataFrame | None = None, n: int = 3) -> pd.Series:
        """Os n indicadores que mais somaram pontos, em texto (valores originais, se dados)."""
        p, valores = self.pontos(d), d if valores is None else valores
        out = []
        for idx, linha in p.iterrows():
            top = linha[linha >= 1].sort_values(ascending=False).head(n)
            out.append("; ".join(f"{NOMES[c][0]}: {formatar(c, valores.at[idx, c])} (+{round(v)})" for c, v in top.items()))
        return pd.Series(out, index=d.index)
