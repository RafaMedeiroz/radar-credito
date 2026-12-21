"""Scorecard de crédito vs. referências (ver docs/scorecard-pre-registro.md)."""
import json, warnings
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
warnings.filterwarnings("ignore")
exec(open("estudos/2-credito/credito.py", encoding="utf-8").read().split("# ---------- modelos")[0])

# ---------- contas extras para o Altman Z'' ----------
ext = []
for D in YEARS:
    y = D - 1; f = f"dfp_cia_aberta_{y}/dfp_cia_aberta"; st = {}
    for t in ("BPA", "BPP", "DRE"):
        cols = ["CNPJ_CIA", "DT_REFER", "ORDEM_EXERC", "CD_CONTA", "VL_CONTA"]
        a = RD(f"{f}_{t}_con_{y}.csv", usecols=cols); b = RD(f"{f}_{t}_ind_{y}.csv", usecols=cols)
        a = a[(a.ORDEM_EXERC == "ÚLTIMO") & (a.DT_REFER == f"{y}-12-31")]; b = b[(b.ORDEM_EXERC == "ÚLTIMO") & (b.DT_REFER == f"{y}-12-31")]
        st[t] = pd.concat([a, b[~b.CNPJ_CIA.isin(a.CNPJ_CIA)]])
    g = lambda t, c: st[t][st[t].CD_CONTA == c].drop_duplicates("CNPJ_CIA").set_index("CNPJ_CIA").VL_CONTA.astype(float)
    A = g("BPA", "1"); PL = g("BPP", "2.03")
    RE = g("BPP", "2.03.04").reindex(A.index).fillna(0) + g("BPP", "2.03.05").reindex(A.index).fillna(0)
    e = pd.DataFrame({"x1": (g("BPA", "1.01") - g("BPP", "2.01")) / A, "x2": RE / A, "x3": g("DRE", "3.05") / A, "x4": PL / (A - PL)})
    e = e.replace([np.inf, -np.inf], np.nan); e["D"] = D; ext.append(e.rename_axis("c").reset_index())
T = T.merge(pd.concat(ext), on=["c", "D"], how="left")
T.loc[~T.valido, ["x1", "x2", "x3", "x4"]] = np.nan
T[["x1", "x2", "x3", "x4"]] = T[["x1", "x2", "x3", "x4"]].clip(-5, 5)
T["z"] = 6.56 * T.x1 + 3.26 * T.x2 + 6.72 * T.x3 + 1.05 * T.x4

CONT = ["liab", "debt", "liq", "cash", "roa", "cov", "size"]
BIN = ["negpl", "loss", "gc", "nonclean"]
NUM_B1 = ["liab", "negpl", "debt", "liq", "cash", "roa", "loss", "cov", "size"]
NUM_B2 = NUM_B1 + ["gc", "nonclean"]
PDO = 20  # escala relativa: 20 pontos a mais = chance de pedido duas vezes maior (sem âncora absoluta)

def prep(tr, te, cols):
    q = tr[cols].quantile([.01, .99]); med = tr[cols].median()
    f = lambda d: d[cols].clip(q.iloc[0], q.iloc[1], axis=1).fillna(med)
    mu, sd = f(tr).mean(), f(tr).std().replace(0, 1)
    return ((f(tr) - mu) / sd).values, ((f(te) - mu) / sd).values
def logit(tr, te, cols):
    a, b = prep(tr, te, cols); return LogisticRegression(C=0.5, class_weight="balanced", max_iter=2000).fit(a, tr.y).predict_proba(b)[:, 1]

class Scorecard:
    """Faixas por quartis do treino, risco em ordem coerente (faixas unidas) e só coeficientes com o sinal certo."""
    def fit(self, tr):
        self.edges, self.woe = {}, {}
        P, N = tr.y.sum(), (1 - tr.y).sum()
        for c in CONT + BIN:
            if c in CONT:
                e = list(np.unique(np.nanquantile(tr[c], [.25, .5, .75])))
                sgn = np.sign(tr[[c]].assign(y=tr.y).corr(method="spearman").iloc[0, 1]) or 1
                while len(e) > 0:                      # une faixas vizinhas até a taxa de eventos ficar monótona
                    b = np.searchsorted(e, tr[c].values, side="right")
                    r = pd.Series(tr.y.values).groupby(b).agg(["sum", "size"])
                    rate = (r["sum"] + .5) / (r["size"] + 1)
                    viol = [i for i in range(len(rate) - 1) if sgn * (rate.iloc[i + 1] - rate.iloc[i]) < 0]
                    if not viol: break
                    del e[viol[0]]
                self.edges[c] = np.array(e)
            b = self._bin(tr, c)
            t = pd.crosstab(b, tr.y).reindex(columns=[0, 1], fill_value=0)
            self.woe[c] = np.log(((t[1] + .5) / (P + .5)) / ((t[0] + .5) / (N + .5))).to_dict()
        self.vars = CONT + BIN
        while True:                                   # tira o indicador com sinal invertido e refaz
            self.lr = LogisticRegression(C=0.5, class_weight="balanced", max_iter=2000).fit(self._woe(tr), tr.y)
            co = self.lr.coef_[0]
            if (co > 0).all() or len(self.vars) == 1: break
            self.vars = [v for v, k in zip(self.vars, co) if v != self.vars[int(np.argmin(co))]]
        return self
    def _bin(self, d, c):
        v = d[c]
        if c in CONT: b = np.searchsorted(self.edges[c], v.values, side="right").astype(object)
        else: b = v.values.astype(object)
        return pd.Series(b, index=d.index).astype(str)
    def _woe(self, d):
        return np.column_stack([self._bin(d, c).map(self.woe[c]).fillna(0).values for c in self.vars])
    def points(self, d):
        return (self._woe(d) * self.lr.coef_[0]) * (PDO / np.log(2))
    def score(self, d):
        return self.points(d).sum(1)
    def table(self):
        fac = PDO / np.log(2); rows = []
        for i, c in enumerate(self.vars):
            for b, w in sorted(self.woe[c].items()):
                lab = b
                if c in CONT:
                    e = self.edges[c]; k = int(b)
                    lab = ("todas" if len(e) == 0 else f"< {e[0]:.3g}" if k == 0 else f"≥ {e[-1]:.3g}" if k == len(e) else f"{e[k-1]:.3g} a {e[k]:.3g}")
                rows.append({"indicador": c, "faixa": lab, "pontos": round(w * self.lr.coef_[0][i] * fac)})
        return pd.DataFrame(rows)

rng = np.random.default_rng(0); out = []
for D in YEARS:
    te = T[T.D == D].copy(); tr = T[T.D < D].copy()
    if tr.D.nunique() < 2 or tr.y.sum() < 5: continue
    med = tr[CONT + BIN].median()                      # ausente = mediana do treino (sem usar o "ausente" como sinal)
    tr[CONT + BIN] = tr[CONT + BIN].fillna(med); te[CONT + BIN] = te[CONT + BIN].fillna(med)
    te["B0"] = rng.random(len(te)); te["B1"] = logit(tr, te, NUM_B1); te["B2"] = logit(tr, te, NUM_B2)
    sc = Scorecard().fit(tr); te["SC"] = sc.score(te)
    te["AZ"] = -te.z.fillna(te.z.median())
    gb = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200, class_weight="balanced", random_state=0)
    te["GB"] = gb.fit(tr[NUM_B2], tr.y).predict_proba(te[NUM_B2])[:, 1]
    for frac in (0.1, 0.2):
        k = int(np.ceil(frac * len(te)))
        for m in ["B0", "B1", "B2", "SC", "AZ", "GB"]:
            te[f"top{int(frac*100)}_{m}"] = te[m].rank(ascending=False, method="first") <= k
    out.append(te)
    print(D, "indicadores no scorecard:", sc.vars)
    if D == 2025: last_sc, last_te = sc, te
R = pd.concat(out); R["fase"] = np.where(R.D <= 2020, "ajuste", "teste")
M = ["B0", "B1", "B2", "SC", "AZ", "GB"]; ev = R[R.y == 1]
for frac in (10, 20):
    print(f"\nAcerto nos {frac}% do topo (eventos na lista / eventos):")
    print(ev.groupby("fase")[[f"top{frac}_{m}" for m in M]].mean().round(3).assign(eventos=ev.groupby("fase").size()).to_string())
E = ev[ev.fase == "teste"]
for m in ["B2", "SC", "AZ", "GB"]:
    for ref in ["B1", "B2"]:
        if m == ref: continue
        d = (E[f"top10_{m}"].astype(int) - E[f"top10_{ref}"].astype(int)).values
        bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
        print(f"{m} - {ref}: {d.mean():+.3f} ({int(d.sum()):+d} eventos)  IC95 [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}]")
print("\npor ano (eventos pegos nos 10%):")
print(R[R.fase == "teste"].groupby("D").apply(lambda g: pd.Series({"eventos": g.y.sum(), **{m: int(g[g.y == 1][f"top10_{m}"].sum()) for m in M}})).to_string())
tab = last_sc.table(); tab.to_csv("scorecard_tabela_2025.csv", index=False); print("\nTabela de pontos (treino 2016–2024):"); print(tab.to_string(index=False))
P = pd.DataFrame(last_sc.points(last_te), columns=last_sc.vars, index=last_te.c).round().astype(int)
P["total"] = P.sum(1); P["pos"] = P.total.rank(ascending=False, method="first").astype(int); P["y"] = last_te.y.values
P.to_csv("scorecard_pontos_2025.csv"); print("\nEventos de 2025 e seus pontos:"); print(P[P.y == 1].sort_values("pos").to_string())
R.drop(columns=["aud_txt", "tit"]).to_csv("scorecard_resultado.csv", index=False)
