# 3D-Population-Maps

## Tanzania in red, white and blue

This tutorial explains how Hemed Lungo's Tanzania population-density map and 20-second vertical video were made. Every raised hexagon represents a populated Kontur H3 cell. Height grows linearly with people per square kilometre. Colour follows a logarithmic density ramp so small settlements remain visible alongside Dar es Salaam.

**Tools:** Python and NumPy for the data, Blender Cycles for the 3D rendering, Pillow for the portrait layout, and FFmpeg for the video.

### 1. Get the inputs

- Download the [Tanzania Kontur GeoPackage](https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/kontur_population_TZ_20231101.gpkg.gz) and decompress it. The source is Kontur Population, release 2023-11-01, CC BY 4.0.
- Use Natural Earth 1:10m country and lake boundaries for the land surface. Keep offshore islands, including Unguja and Pemba. [Natural Earth](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-countries/)
- Use named places and their longitude and latitude for label anchors. The Tanzania edit used GeoNames. [Tanzania place-name download](https://download.geonames.org/export/dump/TZ.zip)

### 2. Turn population counts into heights and colours

Read each hexagon's population and geometry from the GeoPackage. Reproject the vertices to a Tanzania-centred Lambert azimuthal equal-area projection. The Tanzania render used `+proj=laea +lat_0=-6 +lon_0=35 +units=km`. Calculate polygon area in square kilometres and divide population by that area. Keep the original H3 resolution 8 cells.

Make each cell a hexagonal prism, with the top and side faces using the same density colour. The Tanzania portrait scene scales the tallest prism to roughly 12.5% of the longer map extent. Use a single height scale for the entire scene, including all the close-ups.

This NumPy snippet shows the colour mapping. The positions in `stops` are powers of ten. Blend between stops in sRGB, then convert to linear RGB for Blender's material input.

```python
import numpy as np

stops = [0, 1, 1.8, 2.6, 3.4, 4.15]
colours = np.array([
    [215, 38, 40],
    [232, 84, 66],
    [250, 246, 240],
    [244, 246, 250],
    [70, 135, 225],
    [25, 90, 215],
]) / 255.0

density = population / area_km2
log_density = np.log10(np.maximum(density, 1))
srgb = np.stack(
    [np.interp(log_density, stops, channel) for channel in colours.T],
    axis=-1,
)
linear_rgb = np.where(
    srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4
)
```

Use the same ramp in the legend with labels at **≤1, 10, 100, 1,000 and 10,000+ people/km²**. The map uses red for sparse settlement and deep blue for the highest densities.

### 3. Render the scene in Blender

Use Python through Blender's `bpy` API to create the prisms and assign their colours. A thin red land surface carries the coastline beneath the prisms. A warm ground plane catches the shadows. Render in **Cycles** with an orthographic plan-oblique camera tilted about **50° from vertical**. The low sun sits **15° above the horizon** at **282° azimuth**, with ambient fill. The long shadows come from the 3D geometry.

The Tanzania edit rendered the map once at high resolution, then cropped that render into regional views. The practical starting point for reproducing the geometry and lighting is Stamen's upstream Blender pipeline. Its README provides the installation commands and explains how to run Blender as a Python module. [Stamen's Prompted Population Maps](https://github.com/stamen/prompted-population-maps)

After following the upstream quick-start setup, add this entry to the upstream `pipeline/regions.py`:

```python
R["tanzania"] = dict(
    title="Tanzania",
    kontur=["TZ"],
    bnd=("ne0", ["United Republic of Tanzania"]),
    national=True,
    res=8,
    lakes=True,
    credit="Natural Earth 1:10m",
    cities=[
        ("Mwanza", 32.9000, -2.5167),
        ("Mpanda", 31.0695, -6.3438),
        ("Dodoma", 35.7395, -6.1722),
        ("Dar es Salaam", 39.2695, -6.8235),
        ("Zanzibar City", 39.1979, -6.1639),
        ("Mbeya", 33.4500, -8.9000),
    ],
)
```

From the upstream repository root, render a preview before starting the final render:

```bash
pipeline/fetch_data.sh TZ
pipeline/make_map.sh tanzania preview
pipeline/make_map.sh tanzania final
```

### 4. Lay out the vertical shots

Place crops of the high-resolution render on a **1080 × 1920** canvas. Project the city coordinates through the same map camera before adding leader lines and labels. Keep the density legend visible on every shot. For the original 20-second edit, prepare five PNGs, each held for four seconds.

| Time | PNG | View |
| --- | --- | --- |
| 0:00–0:04 | `frame_0.png` | Full Tanzania overview |
| 0:04–0:08 | `frame_1.png` | Lake Victoria and the northwest |
| 0:08–0:12 | `frame_2.png` | Dar es Salaam and Zanzibar |
| 0:12–0:16 | `frame_3.png` | Southern highlands and coast |
| 0:16–0:20 | `frame_4.png` | Enlarged full-country view, including Unguja and Pemba |

### 5. Export the WhatsApp Status video

Save this as `frames.txt` alongside the five PNGs. Repeat the last file so FFmpeg retains its full four-second hold.

```text
file frame_0.png
duration 4
file frame_1.png
duration 4
file frame_2.png
duration 4
file frame_3.png
duration 4
file frame_4.png
duration 4
file frame_4.png
```

Run FFmpeg from the directory containing the frames. This creates a 20-second, 30 fps H.264 MP4 with phone-compatible pixel formatting.

```bash
ffmpeg -f concat -safe 0 -i frames.txt -vf fps=30 -t 20 -c:v libx264 -preset fast -crf 15 -pix_fmt yuv420p -movflags +faststart Tanzania_Population_Status.mp4
```

Verify the duration and dimensions before sharing.

```bash
ffprobe -v error -show_entries stream=codec_name,width,height:format=duration -of default=nw=1 Tanzania_Population_Status.mp4
```

Expected output is **H.264**, **1080 × 1920**, and **20 seconds**. Check the last shot for the full national outline and both main Zanzibar islands.
