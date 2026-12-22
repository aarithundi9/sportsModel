"""Pre-registered NBA model variants (reports/PREREG_NBA_MODEL.md).

Margin target: final regulation home margin Y = M_reg; remaining R = Y - M.
  M0: mu = beta*d*tau - kappa*M*tau;                     log s = ls + g*log(tau)
  M1: M0 + h*poss*min(1, secs_left/24)
  M2: M1 and log s += c1*log(L/228) + c2*|M|/(10*sqrt(tau+0.01)) + c3*late_close
  M3: M2 with Student-t errors (log nu fitted)
Total target: P_final (incl. OT); remaining = P_final - P_now.
  T0: mu = a*L*tau + b*surprise*tau/(1-tau);              s = sqrt((e^ls*tau^g)^2 + e^lo^2)
  T1: T0 + ht*|poss|*min(1, secs_left/24); log of the tau part += c1*log(L/228)
      + c2*|M|/(10*sqrt(tau+0.01)) + c3*late_close
All fitted by maximum likelihood (discretised: s_eff = sqrt(s^2 + 0.25)).
Distribution output: CDF at half-integer thresholds, so scoring uses the ranked probability
score (the CRPS for integer outcomes).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import minimize

T = 2880.0
D_MEAN_L = 228.0


def tau_of(x):
    return np.clip(x.secs_left.values / T, 1e-4, 1)


class Margin:
    def __init__(self, name, sigma0):
        self.name, self.sigma0, self.v = name, sigma0, None

    def d(self, x):
        return self.sigma0 * stats.norm.ppf(np.clip(x.p_pre.values, 0.01, 0.99))

    def init(self):
        v = [0.95, 0.4, np.log(14.0), 0.44]
        if self.name in ("M1", "M2", "M3"):
            v += [0.5]
        if self.name in ("M2", "M3"):
            v += [0.0, 0.0, 0.0]
        if self.name == "M3":
            v += [np.log(10.0)]
        return np.array(v)

    def loc_scale(self, x, v):
        tau = tau_of(x)
        M = x.M.values
        mu = v[0] * self.d(x) * tau - v[1] * M * tau
        logs = v[2] + v[3] * np.log(tau)
        if self.name in ("M1", "M2", "M3"):
            mu = mu + v[4] * x.poss.values * np.minimum(1, x.secs_left.values / 24)
        if self.name in ("M2", "M3"):
            logs = logs + v[5] * np.log(x.L.values / D_MEAN_L) \
                + v[6] * np.abs(M) / (10 * np.sqrt(tau + 0.01)) + v[7] * x.late_close.values
        s = np.sqrt(np.exp(logs) ** 2 + 0.25)
        return M + mu, s

    def nu(self, v):
        return np.exp(v[8]) + 2 if self.name == "M3" else None

    def logpdf(self, x, v):
        loc, s = self.loc_scale(x, v)
        y = x.M_reg.values
        if self.name == "M3":
            return stats.t.logpdf(y, self.nu(v), loc, s)
        return stats.norm.logpdf(y, loc, s)

    def fit(self, x):
        r = minimize(lambda v: -self.logpdf(x, v).mean(), self.init(), method="Nelder-Mead",
                     options={"maxiter": 20000, "maxfev": 20000, "xatol": 1e-6, "fatol": 1e-8})
        r = minimize(lambda v: -self.logpdf(x, v).mean(), r.x, method="Powell")
        self.v = r.x
        return self

    def cdf(self, x, ks):
        """P(Y <= k) for each row (rows x len(ks))."""
        loc, s = self.loc_scale(x, self.v)
        z = (np.asarray(ks)[None, :] - loc[:, None]) / s[:, None]
        if self.name == "M3":
            return stats.t.cdf(z, self.nu(self.v))
        return stats.norm.cdf(z)


class Total:
    def __init__(self, name):
        self.name, self.v = name, None

    def init(self):
        v = [1.0, 0.0, np.log(16.0), 0.43, np.log(5.0)]
        if self.name == "T1":
            v += [1.0, 0.0, 0.0, 0.0]
        return np.array(v)

    def loc_scale(self, x, v):
        tau = tau_of(x)
        L, P = x.L.values, x.P_now.values
        sur = P - L * (1 - tau)
        mu = v[0] * L * tau + v[1] * sur * tau / np.maximum(1 - tau, 0.05)
        logs = v[2] + v[3] * np.log(tau)
        if self.name == "T1":
            mu = mu + v[5] * np.abs(x.poss.values) * np.minimum(1, x.secs_left.values / 24)
            logs = logs + v[6] * np.log(L / D_MEAN_L) \
                + v[7] * np.abs(x.M.values) / (10 * np.sqrt(tau + 0.01)) + v[8] * x.late_close.values
        s = np.sqrt(np.exp(logs) ** 2 + np.exp(v[4]) ** 2 + 0.25)
        return P + mu, s

    def logpdf(self, x, v):
        loc, s = self.loc_scale(x, v)
        return stats.norm.logpdf(x.P_final.values, loc, s)

    def fit(self, x):
        r = minimize(lambda v: -self.logpdf(x, v).mean(), self.init(), method="Nelder-Mead",
                     options={"maxiter": 20000, "maxfev": 20000, "xatol": 1e-6, "fatol": 1e-8})
        r = minimize(lambda v: -self.logpdf(x, v).mean(), r.x, method="Powell")
        self.v = r.x
        return self

    def cdf(self, x, ks):
        loc, s = self.loc_scale(x, self.v)
        return stats.norm.cdf((np.asarray(ks)[None, :] - loc[:, None]) / s[:, None])


def sigma0_fit(x):
    """Pregame scale: final regulation margin ~ N(sigma0*z, sigma0^2), z = PhiInv(p_pre)."""
    g = x.drop_duplicates("game")
    z = stats.norm.ppf(np.clip(g.p_pre.values, 0.01, 0.99))
    y = g.M_reg.values
    r = minimize(lambda v: -stats.norm.logpdf(y, np.exp(v[0]) * z, np.exp(v[0])).sum(), [np.log(13)])
    return float(np.exp(r.x[0]))


def rps(cdf, y, ks):
    """Ranked probability score per row: sum_k (F(k) - 1{y <= k})^2 over half-integer ks."""
    ind = (y[:, None] <= np.asarray(ks)[None, :]).astype(float)
    return ((cdf - ind) ** 2).sum(1)
