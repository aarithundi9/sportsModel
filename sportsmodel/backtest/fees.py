"""Kalshi quadratic fees. Fee per order = ceil_to_cent(rate * C * P * (1-P)).

We apply maker fees to every NBA/NFL game & spread series (they are
'quadratic_with_maker_fees' today); this is conservative for older periods.
Rounding is per order; ORDER_SIZE sets the assumed contracts per order.
"""
import numpy as np

TAKER = 0.07
MAKER = 0.0175
ORDER_SIZE = 100


def fee_per_contract(price, rate, order_size=ORDER_SIZE):
    price = np.asarray(price, dtype=float)
    raw = rate * order_size * price * (1 - price)
    return np.ceil(np.round(raw * 100, 9)) / 100 / order_size
