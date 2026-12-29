# VM3D Model Positioner

A standalone browser-based tool for visually positioning a 3D GLB model on a WGS 84 globe and recording placement metadata for downstream GIS workflows.

## MVP scope

- Load a local **.glb** file into a 3D globe preview.
- Set latitude, longitude and elevation.
- Set heading, pitch, roll and scale.
- Click the globe to set the horizontal position.
- Export the original GLB unchanged.
- Export a companion JSON file containing WGS 84 placement and orientation metadata.

## Important georeferencing limitation

The JSON file is a **placement sidecar**, not embedded georeferencing. The exported GLB remains unchanged and does not become a georeferenced GLB simply because the JSON is alongside it. ArcGIS Pro does not automatically apply this sidecar when importing the GLB.

Do not enter latitude and longitude as ArcGIS Pro XY offsets. The Pro import offsets are translations relative to the model's existing coordinate origin. A reliable Pro workflow requires establishing the GLB's local origin and axis convention and calculating the required translation and rotation. Verify placement in a scene before creating a scene layer package (SLPK).

## Current limitations

- GLB input only; no FBX, OBJ or other format conversion.
- Preview uses an ellipsoid globe; no local terrain sampling.
- Elevation is height above the WGS 84 ellipsoid, not height above ground or Australian Height Datum (AHD).
- The tool does not create an SLPK or publish to ArcGIS Online.
- Model local origin and axis conventions vary between source applications and must be checked.

## Run locally

Serve this folder with a local static web server. For example, with Python installed:

```bash
python -m http.server 8000
```

Then open http://localhost:8000.

## GitHub Pages

The repository includes a GitHub Actions workflow to publish the site from the repository root. In GitHub, check **Settings → Pages → Build and deployment** and select **GitHub Actions** if it is not already selected.

Expected site URL after successful deployment:

https://virtual-merri.github.io/VM3D-Model-Positioner/

## Privacy

The selected GLB is loaded locally in the browser and is not uploaded to a project server by this app. The globe's OpenStreetMap basemap tiles are requested from the public tile service.
