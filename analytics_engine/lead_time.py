"""[P2-AN-02] Empirical lead-time statistics with Bayesian shrinkage."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

import numpy as np

from analytics_engine.config import LT_CV_PRIOR, LT_SHRINK_K


@dataclass(frozen=True)
class LeadTimeStats:
    l_eff: float
    sigma_l: float
    l_days: int
    obs: int


def lead_time_stats(
    observations: Sequence[int],
    l0: int,
    *,
    k: int = LT_SHRINK_K,
    cv_prior: float = LT_CV_PRIOR,
) -> LeadTimeStats:
    """Compute shrunk effective lead time mean and std from received PO lead times."""
    obs_arr = np.asarray(list(observations), dtype=float)
    n = int(obs_arr.size)
    l0_f = float(l0)
    sigma_prior = float(cv_prior) * l0_f

    if n == 0:
        l_eff = l0_f
        sigma_l = sigma_prior
    else:
        w = n / (n + k)
        l_emp = float(np.mean(obs_arr))
        l_eff = w * l_emp + (1.0 - w) * l0_f
        if n >= 2:
            s_l = float(np.std(obs_arr, ddof=1))
            sigma_l = w * s_l + (1.0 - w) * sigma_prior
        else:
            sigma_l = sigma_prior

    l_days = max(1, min(45, math.ceil(l_eff)))
    return LeadTimeStats(
        l_eff=round(l_eff, 4),
        sigma_l=round(sigma_l, 4),
        l_days=l_days,
        obs=n,
    )
