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
    points = np.array(
        [
            [16, 24, 24],
            [16, 40, 88],
            [16, 64, 64],
            [16, 96, 32],
            [16, 104, 104],
        ],
        dtype=np.float32,
    )
    point_colors = np.array(
        [
            [1.0, 0.2, 0.2, 1.0],
            [0.2, 1.0, 0.2, 1.0],
            [0.2, 0.7, 1.0, 1.0],
            [1.0, 0.9, 0.2, 1.0],
            [1.0, 0.2, 1.0, 1.0],
        ],
        dtype=np.float32,
    )
    viewer.add_points(points, name="points", size=14, face_color=point_colors)
    viewer.dims.current_step = (16, 0, 0)
    app.exec()


if __name__ == "__main__":
    main()
