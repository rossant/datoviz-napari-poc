"""
Minimal napari canvas replacement backed by Datoviz offscreen rendering.

This step renders a static test image through Datoviz using the existing
offscreen PyQt backend.
"""

import numpy as np
from qtpy.QtWidgets import QWidget

import datoviz as dvz
from datoviz.backends.pyqt6 import QtServer


def _make_test_image(width=256, height=256):
    x = np.linspace(0.0, 1.0, width, dtype=np.float32)
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)
    xx, yy = np.meshgrid(x, y)
    return np.ascontiguousarray(0.7 * xx + 0.3 * yy, dtype=np.float32)


class _DummyEmitter:
    def __call__(self, *args, **kwargs):
        del args, kwargs


class _DummyEvents:
    def __init__(self):
        self.key_press = _DummyEmitter()
        self.key_release = _DummyEmitter()


class _DummyBackend:
    def _keyEvent(self, emitter, event):
        del event
        emitter()


class _DummySceneCanvas:
    def __init__(self):
        self.events = _DummyEvents()
        self._backend = _DummyBackend()


class DatovizCanvas:
    """Prototype napari canvas class."""

    def __init__(self, viewer, parent=None, size=(800, 600), **kwargs):
        self.viewer = viewer
        self.parent = parent
        self.size = tuple(size)
        self.kwargs = kwargs
        self.layer_to_visual = {}
        self._scene_canvas = _DummySceneCanvas()
        self._server = None

        self._server = QtServer()
        self.native = self._server.figure(*self.size)
        if parent is not None:
            self.native.setParent(parent)
        self.native.resize(*self.size)
        self.native.setFocusPolicy(self.native.focusPolicy())

        self._init_static_scene()
        self.native.update_image()

    def _init_static_scene(self):
        image = _make_test_image()
        h, w = image.shape

        position = np.array([[0.0, 0.0, 0.0]], dtype=np.float32)
        size = np.array([[w, h]], dtype=np.float32)
        anchor = np.array([[0.0, 0.0]], dtype=np.float32)
        texcoords = np.array([[0.0, 0.0, 1.0, 1.0]], dtype=np.float32)

        texture = self._server.texture_2D(
            image,
            interpolation="nearest",
            address_mode="clamp_to_edge",
        )
        visual = self._server.image(
            rescale="keep_ratio",
            position=position,
            size=size,
            anchor=anchor,
            texcoords=texcoords,
            colormap="viridis",
            texture=texture,
        )
        panel = self.native.panel()
        panel.add(visual)
        panel.update()
        self.native.update()

    def add_layer_visual_mapping(self, layer, visual):
        self.layer_to_visual[layer] = visual

    def remove_layer_visual_mapping(self, layer):
        self.layer_to_visual.pop(layer, None)

    def screenshot(self, *args, **kwargs):
        del args, kwargs
        width = max(1, self.native.width())
        height = max(1, self.native.height())
        return np.zeros((height, width, 4), dtype=np.uint8)

    def destroy(self):
        if self.native is not None:
            self.native.deleteLater()
            self.native = None
        if self._server is not None:
            del self._server
            self._server = None

    def delete(self):
        self.destroy()
