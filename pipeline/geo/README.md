# Boundary files

| File | From | Underlying data |
|------|------|-----------------|
| `states-albers-10m.json` | [us-atlas](https://github.com/topojson/us-atlas) 3.0.1 (ISC) | U.S. Census Bureau cartographic boundary files, 1:10m, projected to Albers USA |
| `countries-50m.json` | [world-atlas](https://github.com/topojson/world-atlas) 2.0.2 (ISC) | Natural Earth 1:50m admin-0 countries (public domain) |

`python -m mapgen basemaps` turns these into `frontend/public/basemaps/*.json`.
