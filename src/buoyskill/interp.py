"""Linear interpolation inside the triangle that holds a point, for any mesh of triangles."""
import numpy as np


def grid_triangles(wet):
    """Split each cell of a 2-D grid into two triangles of flattened node numbers, using only cells with 4 wet corners."""
    n = np.arange(wet.size).reshape(wet.shape)
    a, b, c, d = n[:-1, :-1], n[:-1, 1:], n[1:, 1:], n[1:, :-1]
    ok = wet[:-1, :-1] & wet[:-1, 1:] & wet[1:, 1:] & wet[1:, :-1]
    return np.concatenate([np.stack([p[ok] for p in t], axis=1) for t in ((a, b, c), (a, c, d))])


def triangle_weights(x, y, triangles, px, py):
    """Nodes and barycentric weights of the triangle that holds the point (px, py)."""
    tx, ty = x[triangles], y[triangles]
    near = np.flatnonzero(
        (tx.min(1) <= px) & (tx.max(1) >= px) & (ty.min(1) <= py) & (ty.max(1) >= py)
    )
    for k in near:
        w = np.linalg.solve(np.stack([tx[k], ty[k], np.ones(3)]), [px, py, 1.0])
        if w.min() >= -1e-9:
            return triangles[k], w
    raise ValueError(f"no wet triangle holds the point ({px}, {py})")
