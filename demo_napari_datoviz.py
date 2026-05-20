"""
Minimal launcher for the napari + Datoviz proof of concept.

This step launches a full napari window while forcing the Datoviz canvas into
the internal QtViewer construction path.
"""

import contextlib

from datoviz_canvas import DatovizCanvas
from sample_data import make_points, make_volume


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
    volume = make_volume()
    viewer.add_image(volume, name="volume", colormap="inferno", contrast_limits=(0.2, 0.8))
    points, point_colors = make_points(volume, samples_per_slice=64)

    viewer.add_points(
        points,
        name="points",
        size=14,
        face_color=point_colors,
    )
    viewer.dims.current_step = (volume.shape[0] // 2, 0, 0)
    app.exec()


if __name__ == "__main__":
    main()
