import numpy as np
from .data import check


def encode(x, method):
    x = check(x)
    if method == "last":
        return np.repeat(x[:, -1:], 5, axis=1)
    if method == "fifo":
        q = np.zeros((len(x), 8), np.int8)
        for bit in x.T:
            q[:, 1:] = q[:, :-1]
            q[:, 0] = bit
        return np.column_stack((q[:, [0, 1, 3, 7]], q[:, 1] ^ q[:, 3]))
    state = np.zeros((len(x), 3))
    alpha = np.array([0.2, 0.5, 0.8])
    for bit in x.T:
        b = bit[:, None]
        if method == "ema":
            state = (1 - alpha) * state + alpha * b
        elif method == "ring":
            state = np.tanh(
                0.8 * np.roll(state, 1, axis=1) + [0.2, 0.5, 0.9] * (2 * b - 1)
            )
        else:
            raise ValueError(method)
    return state
