"""
Minimal launcher for the napari + Datoviz proof of concept.

This step launches a full napari window while forcing the Datoviz canvas into
the internal QtViewer construction path.
"""

import contextlib
import numpy as np

from datoviz_canvas import DatovizCanvas


@contextlib.contextmanager
def patched_qt_viewer(canvas_class):
    import napari._qt.qt_main_window as qt_main_window
    from napari._qt.qt_viewer import QtViewer as BaseQtViewer

    class PatchedQtViewer(BaseQtViewer):
        def __init__(self, viewer, *args, **kwargs):
            kwargs["canvas_class"] = canvas_class
            super().__init__(viewer, *args, **kwargs)

    original = qt_main_window.QtViewer
    qt_main_window.QtViewer = PatchedQtViewer
    try:
        yield
    finally:
        qt_main_window.QtViewer = original


def main():
    try:
        import napari
        from qtpy.QtWidgets import QApplication
    except Exception as e:  # pragma: no cover - local runtime dependency
        raise RuntimeError(
            "This demo requires napari and qtpy in the current environment."
        ) from e

    app = QApplication.instance() or QApplication([])
    with patched_qt_viewer(DatovizCanvas):
        viewer = napari.Viewer(show=True)
    z = np.linspace(0.0, 1.0, 32, dtype=np.float32)[:, None, None]
    y = np.linspace(0.0, 1.0, 128, dtype=np.float32)[None, :, None]
    x = np.linspace(0.0, 1.0, 128, dtype=np.float32)[None, None, :]
    volume = np.ascontiguousarray(0.5 * z + 0.3 * y + 0.2 * x, dtype=np.float32)
    viewer.add_image(volume, name="volume", colormap="inferno", contrast_limits=(0.2, 0.8))
    nz, ny, nx = volume.shape
    z_idx = np.arange(nz, dtype=np.float32)
    phase = 2.0 * np.pi * z_idx / max(nz - 1, 1)

    tracks = []
    track_colors = []
    track_sizes = []
    specs = [
        (0.5, 0.5, 28.0, 18.0, 0.0, 0.0),
        (0.32, 0.72, 18.0, 26.0, np.pi / 3.0, np.pi / 5.0),
        (0.74, 0.34, 22.0, 14.0, np.pi / 2.0, np.pi / 7.0),
    ]
    base_colors = np.array(
        [
            [1.0, 0.35, 0.20, 1.0],
            [0.15, 0.95, 0.55, 1.0],
            [0.25, 0.70, 1.00, 1.0],
        ],
        dtype=np.float32,
    )

    for i, (cx, cy, ax, ay, px, py) in enumerate(specs):
        x_track = cx * (nx - 1) + ax * np.cos(phase + px)
        y_track = cy * (ny - 1) + ay * np.sin(phase + py)
        x_track = np.clip(x_track, 6.0, nx - 7.0)
        y_track = np.clip(y_track, 6.0, ny - 7.0)

        points = np.column_stack((z_idx, y_track, x_track)).astype(np.float32)
        tracks.append(points)

        values = volume[z_idx.astype(np.int32), y_track.astype(np.int32), x_track.astype(np.int32)]
        values = values.astype(np.float32)
        values = (values - values.min()) / max(float(np.ptp(values)), 1e-6)
        colors = np.tile(base_colors[i], (nz, 1))
        colors[:, :3] *= 0.45 + 0.55 * values[:, None]
        track_colors.append(colors)

        sizes = (10.0 + 8.0 * values).astype(np.float32)
        track_sizes.append(sizes)

    points = np.concatenate(tracks, axis=0)
    point_colors = np.concatenate(track_colors, axis=0)
    point_sizes = np.concatenate(track_sizes, axis=0)

    viewer.add_points(
        points,
        name="points",
        size=point_sizes,
        face_color=point_colors,
    )
    viewer.dims.current_step = (nz // 2, 0, 0)
    app.exec()


if __name__ == "__main__":
    main()
