import numpy as np

OBS = np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]])
PENALTIES = (0.001, 0.1, 1.0)


def features(p, shots, seed):
    if (
        not np.isfinite(p).all()
        or p.min() < -1e-10
        or np.max(abs(p.sum(1) - 1)) > 1e-10
    ):
        raise ValueError("probabilities")
    p = np.maximum(p, 0)
    p /= p.sum(1, keepdims=True)
    if shots is None:
        return p @ OBS
    if type(shots) is not int or shots <= 0:
        raise ValueError("shots")
    rng = np.random.Generator(np.random.PCG64([seed, 1]))
    # Fixed stride per episode even for short prefixes.
    u = rng.random((len(p), max(512, shots)))[:, :shots]
    c = p.cumsum(1)
    counts = np.column_stack([(u < c[:, i : i + 1]).sum(1) for i in range(3)])
    return (
        np.diff(np.pad(counts, ((0, 0), (1, 1)), constant_values=(0, shots)), axis=1)
        @ OBS
        / shots
    )


def fit(f, y, n):
    if not np.isfinite(f).all() or not np.isfinite(y).all():
        raise ValueError("nonfinite")
    mean, std = f[:n].mean(0), f[:n].std(0)
    std[np.ptp(f[:n], axis=0) == 0] = 1
    z = np.column_stack(((f - mean) / std, np.ones(len(f))))
    a = z[:n]
    weights = np.stack(
        [
            np.linalg.solve(a.T @ a + np.diag([p, p, p, 0]), a.T @ y[:n])
            for p in PENALTIES
        ]
    )
    scores = ((z[n:] @ weights >= 0.5) == y[n:]).sum(1)
    best = scores.argmax(0)
    return mean, std, weights[best, :, np.arange(y.shape[1])].T, best


def predict(f, model):
    mean, std, w, _ = model
    if not np.isfinite(f).all():
        raise ValueError("nonfinite")
    return (np.column_stack(((f - mean) / std, np.ones(len(f)))) @ w >= 0.5).astype(
        np.int8
    )
