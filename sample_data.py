import numpy as np


def make_volume():
    z = np.linspace(0.0, 1.0, 32, dtype=np.float32)[:, None, None]
    y = np.linspace(0.0, 1.0, 128, dtype=np.float32)[None, :, None]
    x = np.linspace(0.0, 1.0, 128, dtype=np.float32)[None, None, :]
    return np.ascontiguousarray(0.5 * z + 0.3 * y + 0.2 * x, dtype=np.float32)


def make_points(volume, samples_per_slice=64):
    nz, ny, nx = volume.shape
    theta = np.linspace(0.0, 2.0 * np.pi, samples_per_slice, endpoint=False, dtype=np.float32)
    z_idx = np.arange(nz, dtype=np.float32)
    phase = 2.0 * np.pi * z_idx[:, None] / max(nz - 1, 1)
    angle = theta[None, :] + 0.45 * phase

    x_center = 0.5 * (nx - 1) + 7.0 * np.cos(phase)
    y_center = 0.5 * (ny - 1) + 6.0 * np.sin(phase + 0.6)
    base_radius = 0.26 * min(nx, ny)
    radial = base_radius * (
        1.0
        + 0.13 * np.sin(3.0 * theta[None, :] + 1.4 * phase)
        + 0.06 * np.cos(5.0 * theta[None, :] - 0.8 * phase)
    )

    x = x_center + radial * np.cos(angle)
    y = y_center + 0.82 * radial * np.sin(angle)
    z = np.broadcast_to(z_idx[:, None], x.shape)

    x = np.clip(x, 0.0, nx - 1.0).reshape(-1)
    y = np.clip(y, 0.0, ny - 1.0).reshape(-1)
    z = z.reshape(-1)

    points = np.column_stack((z, y, x)).astype(np.float32)

    z_sample = z.astype(np.int32)
    y_sample = np.rint(y).astype(np.int32)
    x_sample = np.rint(x).astype(np.int32)
    values = volume[z_sample, y_sample, x_sample].astype(np.float32)
    values = (values - values.min()) / max(float(np.ptp(values)), 1e-6)

    color_angle = np.broadcast_to(theta[None, :], (nz, samples_per_slice)).reshape(-1)
    n_points = nz * samples_per_slice
    point_colors = np.column_stack(
        (
            0.55 + 0.45 * np.cos(color_angle),
            0.55 + 0.45 * np.cos(color_angle + 2.0 * np.pi / 3.0),
            0.55 + 0.45 * np.cos(color_angle + 4.0 * np.pi / 3.0),
            np.ones(n_points, dtype=np.float32),
        )
    ).astype(np.float32)
    point_colors[:, :3] *= 0.45 + 0.55 * values[:, None]
    return points, point_colors
