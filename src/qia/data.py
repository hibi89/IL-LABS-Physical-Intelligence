import numpy as np

TASKS = ("d1", "d2", "d4", "d8", "xor")


def check(x):
    x = np.asarray(x)
    if x.ndim != 2 or not len(x) or x.shape[1] < 8 or not np.isin(x, [0, 1]).all():
        raise ValueError("expected binary episodes of length >=8")
    return x.astype(np.int8, copy=False)


def labels(x):
    x = check(x)
    return np.column_stack((x[:, [-1, -2, -4, -8]], x[:, -2] ^ x[:, -4]))


def sample(seed, sizes):
    rng = np.random.Generator(np.random.PCG64(seed))
    ids = rng.choice(65536, sum(sizes), replace=False)
    x = ((ids[:, None] >> np.arange(15, -1, -1)) & 1).astype(np.int8)
    if len(set(ids)) != len(ids) or len(np.unique(x, axis=0)) != len(x):
        raise ValueError("duplicate episode")
    return ids, x
