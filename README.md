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
