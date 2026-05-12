"""
Minimal napari canvas replacement backed by Datoviz offscreen rendering.

This step renders the first napari Image layer through the existing offscreen
PyQt backend.
"""

import ctypes

import numpy as np
from qtpy.QtCore import Qt, Signal
from qtpy.QtGui import QImage, QPainter
from qtpy.QtWidgets import QWidget

import datoviz as dvz
from datoviz.backends.pyqt6 import QtServer
from datoviz._figure import Figure

_DEFAULT_COLORMAP = "viridis"
_COLORMAP_ALIASES = {
    "grey": "gray",
}
_DATOVIZ_COLORMAPS = frozenset(dvz.colormaps())
_NAPARI_TO_DATOVIZ_SYMBOLS = {
    "o": "disc",
    "disc": "disc",
    "ring": "ring",
    "square": "square",
    "diamond": "diamond",
    "cross": "cross",
    "x": "asterisk",
    "star": "asterisk",
    "arrow": "arrow",
    "tailed_arrow": "arrow",
    "triangle_up": "triangle",
    "triangle_down": "triangle",
    "hbar": "hbar",
    "vbar": "vbar",
    "clobber": "cross",
}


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
        self._figure = None
        self._panel = None
        self._image_layer = None
        self._points_layer = None
        self._texture = None
        self._visual = None
        self._points_visuals = {}
        self._texture_shape = None
        self._current_colormap = _DEFAULT_COLORMAP
        self._current_texture_mode = "colormap"
        self._image_shape = None
        self._image = None
        self._image_bytes = None

        self._server = QtServer()
        c_figure = dvz.figure(self._server.c_scene, self.size[0], self.size[1], 0)
        self._figure = Figure(c_figure, app=self._server)
        self.native = _DatovizCanvasWidget(self, parent=parent)
        self.native.resize(*self.size)
        self._panel = self._figure.panel()

        self._connect_viewer_events()
        self._sync_from_viewer()

    def _first_image_layer(self):
        try:
            from napari.layers import Image
        except Exception:
            return None

        for layer in self.viewer.layers:
            if isinstance(layer, Image):
                return layer
        return None

    def _first_points_layer(self):
        try:
            from napari.layers import Points
        except Exception:
            return None

        for layer in self.viewer.layers:
            if isinstance(layer, Points) and getattr(layer, "visible", True):
                return layer
        return None

    def _connect_viewer_events(self):
        self.viewer.layers.events.inserted.connect(self._on_layers_change)
        self.viewer.layers.events.removed.connect(self._on_layers_change)
        self.viewer.dims.events.current_step.connect(self._on_dims_change)
        self.viewer.camera.events.center.connect(self._on_camera_change)
        self.viewer.camera.events.zoom.connect(self._on_camera_change)
        self.native.resized.connect(self._on_resize)

    def _on_layers_change(self, event):
        del event
        self._sync_from_viewer()

    def _on_dims_change(self, event):
        del event
        self._sync_from_viewer()

    def _on_resize(self, event=None):
        del event
        self._update_panel_mvp()
        self._sync_points_layer()
        self.native.update_image()

    def _on_camera_change(self, event=None):
        del event
        self._update_panel_mvp()
        self.native.update_image()

    def _current_2d_slice(self, layer):
        image = np.asarray(layer.data)
        if image.ndim == 2:
            return image
        if image.ndim == 3:
            z = int(self.viewer.dims.current_step[0])
            z = max(0, min(z, image.shape[0] - 1))
            return image[z]
        raise NotImplementedError(
            f"PoC only supports 2D or 3D scalar image data, got shape {image.shape}"
        )

    def _prepare_scalar_image(self, image):
        image = np.asarray(image)
        if image.ndim != 2:
            raise ValueError(f"Expected a 2D scalar image, got shape {image.shape}")
        return np.ascontiguousarray(image.astype(np.float32, copy=False))

    def _normalize_image(self, image, contrast_limits):
        vmin, vmax = map(float, contrast_limits)
        if not np.isfinite(vmin) or not np.isfinite(vmax) or vmax <= vmin:
            return np.zeros_like(image, dtype=np.float32)
        clipped = np.clip(image, vmin, vmax)
        return np.ascontiguousarray((clipped - vmin) / (vmax - vmin), dtype=np.float32)

    def _apply_gamma(self, image, gamma):
        gamma = float(gamma)
        if not np.isfinite(gamma) or gamma <= 0:
            gamma = 1.0
        if gamma == 1.0:
            return image
        return np.ascontiguousarray(np.power(np.clip(image, 0.0, 1.0), gamma), dtype=np.float32)

    def _resolve_colormap(self, layer):
        name = getattr(getattr(layer, "colormap", None), "name", None) or _DEFAULT_COLORMAP
        name = name.strip().lower().replace(" ", "_").replace("-", "_")
        name = _COLORMAP_ALIASES.get(name, name)
        return name if name in _DATOVIZ_COLORMAPS else None

    def _colorize_with_layer_colormap(self, image, layer):
        colormap = getattr(layer, "colormap", None)
        mapper = getattr(colormap, "map", None)
        if mapper is None:
            return None

        try:
            rgba = np.asarray(mapper(image.reshape(-1)), dtype=np.float32)
        except Exception:
            return None

        if rgba.ndim != 2 or rgba.shape[0] != image.size or rgba.shape[1] not in (3, 4):
            return None
        if rgba.shape[1] == 3:
            alpha = np.ones((rgba.shape[0], 1), dtype=np.float32)
            rgba = np.concatenate((rgba, alpha), axis=1)

        rgba = np.clip(rgba, 0.0, 1.0)
        return np.ascontiguousarray(
            (255 * rgba).astype(np.uint8).reshape(image.shape[0], image.shape[1], 4)
        )

    def _prepare_texture_data(self, layer):
        image = self._prepare_scalar_image(self._current_2d_slice(layer))
        image = self._normalize_image(image, layer.contrast_limits)
        image = self._apply_gamma(image, getattr(layer, "gamma", 1.0))

        colormap = self._resolve_colormap(layer)
        if colormap is not None:
            return image, "colormap", colormap

        rgba = self._colorize_with_layer_colormap(image, layer)
        if rgba is not None:
            return rgba, "rgba", None

        return image, "colormap", _DEFAULT_COLORMAP

    def _clear_visual(self):
        if self._visual is not None:
            self._panel.remove(self._visual)
            self._visual = None
        self._texture = None
        self._texture_shape = None
        self._image_shape = None
        self.native.update_image()

    def _clear_points_visual(self):
        for visual in self._points_visuals.values():
            self._panel.remove(visual)
        self._points_visuals = {}
        self.native.update_image()

    def _to_rgba_u8(self, colors, count, opacity=1.0, default=(255, 255, 255, 255)):
        if count <= 0:
            return np.zeros((0, 4), dtype=np.uint8)

        if colors is None:
            rgba = np.tile(np.array(default, dtype=np.float32), (count, 1))
        else:
            rgba = np.asarray(colors)
            if rgba.ndim == 1:
                rgba = np.tile(rgba, (count, 1))
            if rgba.shape[0] != count:
                rgba = np.resize(rgba, (count, rgba.shape[1]))
            rgba = rgba.astype(np.float32, copy=False)
            if rgba.shape[1] == 3:
                alpha = np.ones((count, 1), dtype=np.float32)
                rgba = np.concatenate((rgba, alpha), axis=1)

            if np.nanmax(rgba) <= 1.0:
                rgba *= 255.0

        rgba = np.clip(rgba, 0.0, 255.0)
        opacity = float(opacity)
        if np.isfinite(opacity):
            rgba[:, 3] *= np.clip(opacity, 0.0, 1.0)
        return np.ascontiguousarray(rgba.astype(np.uint8))

    def _broadcast_sizes(self, values, count, default=10.0):
        if count <= 0:
            return np.zeros((0,), dtype=np.float32)

        if values is None:
            return np.full((count,), default, dtype=np.float32)

        size = np.asarray(values, dtype=np.float32).reshape(-1)
        if size.size == 1:
            return np.full((count,), float(size[0]), dtype=np.float32)
        if size.size != count:
            size = np.resize(size, count)
        return np.ascontiguousarray(size)

    def _resolve_marker_shape(self, symbol):
        symbol = str(symbol).strip().lower()
        return _NAPARI_TO_DATOVIZ_SYMBOLS.get(symbol, "disc")

    def _broadcast_symbols(self, values, count, default="disc"):
        if count <= 0:
            return np.zeros((0,), dtype=object)

        if values is None:
            return np.full((count,), default, dtype=object)

        symbols = np.asarray(values, dtype=object).reshape(-1)
        if symbols.size == 1:
            symbols = np.full((count,), symbols[0], dtype=object)
        elif symbols.size != count:
            symbols = np.resize(symbols, count)
        return np.asarray([self._resolve_marker_shape(symbol) for symbol in symbols], dtype=object)

    def _extract_points_data(self, layer):
        if self._image_shape is None:
            return None

        data = np.asarray(getattr(layer, "data", None))
        if data.ndim != 2 or data.shape[1] < 2:
            return None

        if data.shape[1] == 2:
            visible = data
            mask = np.ones(len(data), dtype=bool)
        elif data.shape[1] == 3:
            z = float(self.viewer.dims.current_step[0])
            mask = np.abs(data[:, 0] - z) <= 0.5
            visible = data[mask, 1:]
        else:
            return None

        count = visible.shape[0]
        canvas_width = max(float(self.native.width()), 1.0)
        canvas_height = max(float(self.native.height()), 1.0)
        image_height, image_width = self._image_shape

        positions = np.zeros((count, 3), dtype=np.float32)
        if count > 0:
            y = visible[:, 0].astype(np.float32, copy=False)
            x = visible[:, 1].astype(np.float32, copy=False)
            positions[:, 0] = 2.0 * (x - 0.5 * image_width) / canvas_width
            positions[:, 1] = 2.0 * (0.5 * image_height - y) / canvas_height

        colors = self._to_rgba_u8(
            getattr(layer, "face_color", None),
            len(data),
            opacity=getattr(layer, "opacity", 1.0),
        )
        colors = colors[mask]

        sizes = self._broadcast_sizes(getattr(layer, "size", None), len(data))
        current_size = getattr(layer, "current_size", None)
        if current_size is not None and sizes.size and np.allclose(sizes, sizes[0]):
            sizes = np.full_like(sizes, float(current_size), dtype=np.float32)
        sizes = sizes[mask]

        symbols = self._broadcast_symbols(getattr(layer, "symbol", None), len(data))
        current_symbol = getattr(layer, "current_symbol", None)
        if current_symbol is not None and symbols.size and len(set(symbols.tolist())) == 1:
            symbols = np.full(
                symbols.shape,
                self._resolve_marker_shape(current_symbol),
                dtype=object,
            )
        symbols = symbols[mask]

        return positions, colors, sizes, symbols

    def _create_points_visual(self, positions, colors, sizes, shape):
        visual = self._server.marker(
            position=positions,
            color=colors,
            size=sizes,
            mode="code",
            aspect="filled",
            shape=shape,
        )
        self._panel.add(visual)
        return visual

    def _sync_points_layer(self):
        layer = self._first_points_layer()
        if layer is None or not getattr(layer, "visible", True) or self._image_shape is None:
            self._clear_points_visual()
            return

        points_data = self._extract_points_data(layer)
        if points_data is None:
            self._clear_points_visual()
            return

        positions, colors, sizes, symbols = points_data
        count = len(positions)
        if count == 0:
            self._clear_points_visual()
            return

        groups = {}
        for shape in sorted(set(symbols.tolist())):
            idx = np.flatnonzero(symbols == shape)
            groups[shape] = (positions[idx], colors[idx], sizes[idx])

        self._clear_points_visual()
        for shape, (shape_positions, shape_colors, shape_sizes) in groups.items():
            self._points_visuals[shape] = self._create_points_visual(
                shape_positions, shape_colors, shape_sizes, shape
            )

        if layer is not self._points_layer:
            self._points_layer = layer
            for event_name in (
                "data",
                "face_color",
                "size",
                "current_size",
                "opacity",
                "symbol",
                "current_symbol",
                "visible",
            ):
                emitter = getattr(layer.events, event_name, None)
                if emitter is not None:
                    emitter.connect(self._on_layer_data_change)

        self.native.update_image()

    def _mat4(self, matrix):
        return dvz.mat4(*map(float, np.asarray(matrix, dtype=np.float32).flatten(order="F")))

    def _update_panel_mvp(self):
        if self._visual is None or self._image_shape is None:
            return
        if self.viewer.dims.ndisplay != 2:
            return

        canvas_width = max(float(self.native.width()), 1.0)
        canvas_height = max(float(self.native.height()), 1.0)

        zoom = max(float(self.viewer.camera.zoom), 1e-6)
        center_y, center_x = map(float, self.viewer.camera.center[-2:])
        image_height, image_width = self._image_shape
        pan_x = center_x - 0.5 * image_width
        pan_y = center_y - 0.5 * image_height

        model = np.eye(4, dtype=np.float32)
        view = np.eye(4, dtype=np.float32)
        view[0][3] = -2 * pan_x / canvas_width
        view[1][3] = +2 * pan_y / canvas_height
        proj = np.eye(4, dtype=np.float32)
        proj[0][0] = proj[1][1] = zoom

        dvz.panel_mvpmat(
            self._panel.c_panel,
            self._mat4(model),
            self._mat4(view),
            self._mat4(proj),
        )
        dvz.panel_update(self._panel.c_panel)

    def _zoom_about_canvas_pos(self, x, y, factor):
        factor = float(factor)
        if factor <= 0:
            return

        canvas_width = max(float(self.native.width()), 1.0)
        canvas_height = max(float(self.native.height()), 1.0)
        zoom0 = max(float(self.viewer.camera.zoom), 1e-6)
        zoom1 = max(zoom0 * factor, 1e-6)

        center = list(map(float, self.viewer.camera.center))
        offset_x = float(x) - 0.5 * canvas_width
        offset_y = float(y) - 0.5 * canvas_height

        # Keep the data point under the mouse fixed while changing zoom.
        center[-1] += offset_x * (1.0 / zoom0 - 1.0 / zoom1)
        center[-2] += offset_y * (1.0 / zoom0 - 1.0 / zoom1)

        self.viewer.camera.center = tuple(center)
        self.viewer.camera.zoom = zoom1

    def _render_qimage(self, width, height):
        if width <= 0 or height <= 0:
            return None

        dvz.figure_resize(self._figure.c_figure, width, height)
        dvz.figure_update(self._figure.c_figure)
        dvz.scene_render(self._server.c_scene, self._server.c_server)
        data = dvz.server_grab(self._server.c_server, dvz.figure_id(self._figure.c_figure), 0)
        if data is None:
            return None

        self._image_bytes = bytearray(ctypes.string_at(data, width * height * 3))
        return QImage(
            self._image_bytes,
            width,
            height,
            3 * width,
            QImage.Format.Format_RGB888,
        )

    def _rebuild_visual(self, image, texture_mode, colormap):
        if self._visual is not None:
            self._panel.remove(self._visual)
            self._visual = None
        self._texture = None
        self._texture_shape = image.shape
        self._image_shape = image.shape[:2]

        image_height, image_width = self._image_shape
        position = np.array([[0.0, 0.0, 0.0]], dtype=np.float32)
        size = np.array([[image_width, image_height]], dtype=np.float32)
        texcoords = np.array([[0.0, 0.0, 1.0, 1.0]], dtype=np.float32)

        self._texture = self._server.texture_2D(
            image,
            interpolation="nearest",
            address_mode="clamp_to_edge",
        )
        image_kwargs = dict(
            rescale="keep_ratio",
            position=position,
            size=size,
            texcoords=texcoords,
            texture=self._texture,
            permutation=(1, 0),
        )
        if texture_mode == "colormap":
            image_kwargs["colormap"] = colormap
        else:
            image_kwargs["mode"] = "rgba"

        self._visual = self._server.image(**image_kwargs)
        self._panel.add(self._visual)
        self._update_panel_mvp()
        self._panel.update()

    def _sync_from_viewer(self):
        layer = self._first_image_layer()
        if layer is None or not layer.visible:
            self._clear_visual()
            self._clear_points_visual()
            return

        image, texture_mode, colormap = self._prepare_texture_data(layer)
        self._current_colormap = colormap or _DEFAULT_COLORMAP

        if (
            self._visual is None
            or self._texture_shape != image.shape
            or texture_mode != self._current_texture_mode
        ):
            self._rebuild_visual(image, texture_mode, colormap)
        else:
            self._texture.data(image)
            if texture_mode == "colormap":
                self._visual.set_colormap(self._current_colormap)
            self._update_panel_mvp()

        self._current_texture_mode = texture_mode

        if layer is not self._image_layer:
            self._image_layer = layer
            layer.events.data.connect(self._on_layer_data_change)
            layer.events.colormap.connect(self._on_layer_data_change)
            layer.events.contrast_limits.connect(self._on_layer_data_change)
            layer.events.gamma.connect(self._on_layer_data_change)
            layer.events.visible.connect(self._on_layer_data_change)

        self._sync_points_layer()
        self.native.update_image()

    def _on_layer_data_change(self, event):
        del event
        self._sync_from_viewer()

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
        self._figure = None
        if self._server is not None:
            del self._server
            self._server = None

    def delete(self):
        self.destroy()

    @property
    def screen_changed(self):
        return self.native.screen_changed


class _DatovizCanvasWidget(QWidget):
    resized = Signal()
    screen_changed = Signal(object)

    def __init__(self, canvas, parent=None):
        super().__init__(parent=parent)
        self._canvas = canvas
        self._is_panning = False
        self._last_mouse_pos = None
        self.setMinimumSize(256, 256)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def update_image(self):
        image = self._canvas._render_qimage(self.width(), self.height())
        if image is not None:
            self._canvas._image = image
        self.update()

    def resizeEvent(self, event):  # pragma: no cover - Qt resize path
        super().resizeEvent(event)
        self.update_image()
        self.resized.emit()

    def wheelEvent(self, event):  # pragma: no cover - Qt wheel path
        delta_steps = event.angleDelta().y() / 120.0
        if delta_steps == 0:
            event.ignore()
            return

        factor = 1.1**delta_steps
        pos = event.position()
        self._canvas._zoom_about_canvas_pos(pos.x(), pos.y(), factor)
        event.accept()

    def mousePressEvent(self, event):  # pragma: no cover - Qt mouse path
        if event.button() == Qt.MouseButton.LeftButton:
            self._is_panning = True
            self._last_mouse_pos = event.position()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # pragma: no cover - Qt mouse path
        if self._is_panning and self._last_mouse_pos is not None:
            pos = event.position()
            dx = pos.x() - self._last_mouse_pos.x()
            dy = pos.y() - self._last_mouse_pos.y()
            zoom = max(float(self._canvas.viewer.camera.zoom), 1e-6)

            center = list(self._canvas.viewer.camera.center)
            center[-1] -= dx / zoom
            center[-2] -= dy / zoom
            self._canvas.viewer.camera.center = tuple(center)

            self._last_mouse_pos = pos
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # pragma: no cover - Qt mouse path
        if event.button() == Qt.MouseButton.LeftButton:
            self._is_panning = False
            self._last_mouse_pos = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):  # pragma: no cover - Qt paint path
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self._canvas._image is not None:
            painter.drawImage(self.rect(), self._canvas._image)
        painter.end()
