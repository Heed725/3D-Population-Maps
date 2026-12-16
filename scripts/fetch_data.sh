#!/usr/bin/env bash
# Run from the repository root in Bash or WSL.
set -euo pipefail
out=${1:-data}
mkdir -p "$out"
curl -fL --retry 2 -o "$out/kontur.gz" 'https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/kontur_population_TZ_20231101.gpkg.gz'
gzip -dc "$out/kontur.gz" > "$out/tz.gpkg"
curl -fL --retry 2 -o "$out/countries.zip" 'https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_countries_lakes.zip'
curl -fL --retry 2 -o "$out/TZ.zip" 'https://download.geonames.org/export/dump/TZ.zip'
ogr2ogr -f GeoJSON -overwrite "$out/tz.geojson" "/vsizip/$(cd "$out" && pwd)/countries.zip" -where "ADM0_A3='TZA'"
