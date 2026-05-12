# napari Datoviz PoC

This directory contains a minimal, rough proof of concept for integrating
napari with Datoviz v0.3.

This folder is also an independent local Git repository used only for the PoC
workflow. The goal is to let us checkpoint the prototype between steps without
touching the main `datoviz_0.3` repository history.

Scope for the first iteration:

- custom napari canvas class
- Datoviz offscreen Qt rendering path
- one scalar `Image` layer only
- 2D image or `(z, y, x)` volume slice only

This code is intentionally experimental and is not part of the public Datoviz
API.

Workflow notes:

- commits in this folder belong to the nested local repo only
- the parent repo should ignore `examples/experimental/napari/`
- we can commit here between reviewed steps when requested

## Current status

The PoC currently launches a full napari window while replacing the internal
`QtViewer` canvas with `DatovizCanvas`.

What works now:

- full napari window launch
- Datoviz offscreen rendering inside the main canvas area
- first scalar `Image` layer only
- 2D image display
- `(z, y, x)` volume slicing through the napari dims slider
- layer visibility sync
- colormap sync
- contrast limits sync
- wheel zoom routed into the napari camera model
- rough left-drag pan routed into the napari camera model

What is still rough or experimental:

- pan/zoom currently uses a panel MVP experiment with `dvz_panel_mvpmat()` and
  `dvz_panel_update()`
- camera behavior is only approximate and not yet validated as a correct napari
  mapping
- only one image layer is rendered
- most other napari layer controls are not wired
- no labels, points, shapes, surfaces, overlays, or picking
- performance is expected to be limited because every update still does texture
  upload, offscreen render, framebuffer readback, and Qt repaint

Important implementation notes:

- the stable rendering path for this PoC is:
  napari model -> Datoviz texture update -> Datoviz offscreen render ->
  framebuffer readback -> `QImage` paint
- full-window integration is done by temporarily patching napari's internal
  `QtViewer` construction path in the demo launcher
- the camera work moved away from image-geometry hacks and is currently testing
  panel-level MVP updates

Useful nested-repo checkpoints:

- `ca4ace7` initial scaffold
- `f3fd455` first napari image layer rendered offscreen
- `6c85965` image appearance sync
- `a4630cb` full napari window launch
- `c7306c9` wheel zoom wired into the MVP experiment
- `7346930` current rough pan/zoom MVP experiment
