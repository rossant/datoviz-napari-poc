# napari Datoviz proof-of-concept

This directory contains an experimental proof of concept for embedding a
Datoviz-rendered canvas inside a full napari window.

It is not a production integration and it is not part of the public Datoviz
API. The code here is deliberately narrow and is meant to validate the
rendering path and event plumbing.

![Napari-Datoviz proof of concept](napari.png)

## What the proof-of-concept currently does

- launches a normal napari window from [`demo_napari_datoviz.py`](./demo_napari_datoviz.py)
- patches napari's internal `QtViewer` construction so the main canvas uses
  [`DatovizCanvas`](./datoviz_canvas.py)
- renders the first `napari.layers.Image` layer through Datoviz offscreen
  rendering
- supports 2D scalar images and `(z, y, x)` scalar volumes by displaying the
  current z slice
- syncs image visibility, contrast limits, gamma, and colormap updates
- maps wheel zoom and left-drag pan into the napari camera model
- renders the first visible `napari.layers.Points` layer as a Datoviz marker
  overlay
- for 3D point coordinates, filters points by the current z slice
- syncs points position, face color, size, symbol, opacity, and visibility

## What is still limited

- only the first image layer is rendered
- only the first visible points layer is rendered
- no compositing of multiple image layers
- no support for labels, shapes, vectors, surfaces, tracks, overlays, or picking
- camera behavior is still an approximation of napari's 2D camera semantics
- points are a visual overlay only; native napari canvas interactions are not
  implemented
- the screenshot hook is a stub and does not return the rendered canvas
- integration depends on patching napari internals, so it is brittle by design
- performance is expected to be limited because each refresh still does:
  Datoviz render -> framebuffer readback -> `QImage` repaint

## Rendering path

The current path is:

`napari model -> Datoviz texture / marker update -> Datoviz offscreen render -> framebuffer readback -> Qt paint`

This is useful for validating correctness and interaction wiring, but it is not
the architecture we would want for a real high-performance integration.

## Files

- [`demo_napari_datoviz.py`](./demo_napari_datoviz.py): launches the PoC and
  creates the napari layers
- [`sample_data.py`](./sample_data.py): creates the sample volume and closed
  3D points loop
- [`datoviz_canvas.py`](./datoviz_canvas.py): custom napari canvas replacement
  backed by Datoviz offscreen rendering

## Running

The demo expects a local environment with at least:

- `napari`
- `qtpy`
- `datoviz`

Run:

```bash
python demo_napari_datoviz.py
```

## Status summary

This PoC is currently good enough to demonstrate that a Datoviz-backed canvas
can live inside napari's window and stay roughly synchronized with a subset of
napari state. It is not yet a general layer backend, and the current approach
still has major correctness, API-stability, and performance limitations.
