"""In-game margin fair-value model.

Remaining regulation margin change R = M_reg - M_now, at time fraction left tau:
    R ~ Normal(mu, s^2),  mu = beta * d * tau - kappa * M_now * tau,  s = sigma * tau**gamma
where d = sigma0 * PhiInv(p_pre) is the pregame expected full-game margin implied by the
pregame market price (the only market input), beta scales how much of the pregame edge is
still to come, and kappa is mean reversion of the current lead.

Prices:
    P(home wins)          = Phi((M_now + mu) / s_eff)
    P(home margin > k)    = Phi((M_now + mu - k) / s_eff)
s_eff = sqrt(s^2 + 0.25) smooths the discrete score at tau -> 0 (a tied game at the
buzzer gives 0.5, i.e. an OT coin flip). Ties in regulation are treated as 50/50, which is
what Phi(x/s) gives for a symmetric distribution around a half-integer.

All parameters are fit by least squares / ML on ESPN game states of the discovery sample;
no in-game market prices are used to fit.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
import numpy as np
import pandas as pd
from scipy.stats import norm
from scipy.optimize import minimize

REG_SECS = {"nba": 2880, "nfl": 3600}


@dataclass
class MarginModel:
    league: str
    sigma0: float = 12.0
    beta: float = 1.0
    kappa: float = 0.0
    sigma: float = 12.0
    gamma: float = 0.5

    def d_from_p(self, p_pre):
        p = np.clip(np.asarray(p_pre, float), 0.01, 0.99)
        return self.sigma0 * norm.ppf(p)

    def dist(self, M, secs_left, d):
        tau = np.clip(np.asarray(secs_left, float) / REG_SECS[self.league], 0, 1)
        mu = self.beta * d * tau - self.kappa * np.asarray(M, float) * tau
        s = self.sigma * tau ** self.gamma
        return np.asarray(M, float) + mu, np.sqrt(s ** 2 + 0.25)

    def p_over(self, M, secs_left, d, k=0.0):
        """P(final margin > k) from the perspective of the side whose margin is M and pregame
        expected margin is d. k=0 gives the win probability."""
        loc, s = self.dist(M, secs_left, d)
        return norm.cdf((loc - np.asarray(k, float)) / s)

    @classmethod
    def fit(cls, states: pd.DataFrame, league: str) -> "MarginModel":
        """states: discovery rows of build_states output with p_pre present."""
        st = states.dropna(subset=["p_pre"])
        T = REG_SECS[league]
        # sigma0: at tip, M_final ~ N(sigma0 * z, sigma0^2) with z = PhiInv(p_pre). ML over sigma0.
        tip = st[st.secs_left == T]
        z = norm.ppf(np.clip(tip.p_pre.values, 0.01, 0.99))
        y = tip.M_reg.values
        nll0 = lambda ls: -norm.logpdf(y, np.exp(ls) * z, np.exp(ls)).sum()
        sigma0 = float(np.exp(minimize(lambda v: nll0(v[0]), [np.log(12)]).x[0]))
        # remaining-margin model, fit by ML on all grid states (tau > 0)
        w = st[st.secs_left > 0]
        tau = w.secs_left.values / T
        d = sigma0 * norm.ppf(np.clip(w.p_pre.values, 0.01, 0.99))
        M = w.M.values
        R = w.M_reg.values - M

        def nll(v):
            beta, kappa, ls, gamma = v
            mu = beta * d * tau - kappa * M * tau
            s = np.exp(ls) * tau ** gamma
            return -norm.logpdf(R, mu, np.sqrt(s ** 2 + 0.25)).sum()

        r = minimize(nll, [1.0, 0.0, np.log(sigma0), 0.5], method="Nelder-Mead",
                     options={"maxiter": 4000, "xatol": 1e-5, "fatol": 1e-3})
        beta, kappa, ls, gamma = r.x
        return cls(league, sigma0, float(beta), float(kappa), float(np.exp(ls)), float(gamma))

    def to_dict(self):
        return asdict(self)
