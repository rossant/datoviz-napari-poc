"""
Minimal launcher for the napari + Datoviz proof of concept.

This step only checks whether napari accepts a custom black canvas widget.
"""

import numpy as np

from datoviz_canvas import DatovizCanvas


def main():
    try:
        from napari._qt.qt_viewer import QtViewer
        from napari.components import ViewerModel
        from qtpy.QtWidgets import QApplication
    except Exception as e:  # pragma: no cover - local runtime dependency
        raise RuntimeError(
            "This demo requires napari and qtpy in the current environment."
        ) from e

    app = QApplication.instance() or QApplication([])
    viewer = ViewerModel()
    qt_viewer = QtViewer(viewer, canvas_class=DatovizCanvas)
    qt_viewer.show()
    z = np.linspace(0.0, 1.0, 32, dtype=np.float32)[:, None, None]
    y = np.linspace(0.0, 1.0, 128, dtype=np.float32)[None, :, None]
    x = np.linspace(0.0, 1.0, 128, dtype=np.float32)[None, None, :]
    volume = np.ascontiguousarray(0.5 * z + 0.3 * y + 0.2 * x, dtype=np.float32)
    viewer.add_image(
        volume,
        name="volume",
        colormap="inferno",
        contrast_limits=(0.2, 0.8),
    )
    app.exec()


if __name__ == "__main__":
    main()
