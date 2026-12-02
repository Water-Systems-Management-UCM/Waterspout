# Reference years (multiple calibration sets per model area)

A model area can hold more than one calibration set, typically one per reference year. Users pick a reference year in
Stormchaser; new model runs use that year's calibration set, and results are compared to that year's base case.

## How it works
- `CalibrationSet` has an optional `name` (shown in the year selector, e.g. `2021 (provisional)`) alongside `years`.
  Sets are ordered by id, and the first set is the area's default.
- Each calibration set has its own base case model run (`is_base=True`, `calibration_set` = that set).
- The model area API sends `id`, `years`, `name` and the price/yield correction rows for every calibration set.
- Stormchaser (`feat-year-selector`) keeps the selected set per area, shows a "Reference year" selector on the model
  run list, new run and bulk run pages when an area has more than one set, and switches to a run's own year when the
  run is opened so it is compared with the matching base case. Areas with one calibration set look the same as before.

## Adding a year to an existing area
```
python manage.py add_calibration_set --model_area_id <id> --calibration_file <csv> --years 2021 --name "2021 (provisional)"
```
- Relative paths are read from `waterspout_api/data`; absolute paths are used as they are.
- The file is checked before anything is written: every region (`g`) and crop (`i`) must exist in the area, the model's
  required columns must be present (including `pc` and `pimarginal`), region/crop pairs can't repeat, and any `status`
  column must be `GOOD`. `--check_only` runs the checks without loading.
- It loads the set and creates a `Base Case - <name>` run in one transaction. The run processor then runs the base case.
- `omegawater` must be in $/acre-ft (the same as the existing SLDMWA files). Files that store it per acre will load but
  their base case won't reproduce the input acreage.

## Deploying
1. Run `python manage.py migrate` (migration `0061_calibrationset_name`). Without it every API call fails with
   `no such column: waterspout_api_calibrationset.name`.
2. Add each year with `add_calibration_set`.
3. Relabel existing sets if needed (Django admin, Calibration Sets). The prod SLDMWA set (id 19) is 2020 data with
   `years` set to 2024; set `years`/`name` to 2020 and rename its base run to `Base Case - 2020`.

## Other change
`replace_calibration_set` filtered model runs on a `model_area` field that `ModelRun` doesn't have, so it crashed after
loading the new set. It now moves only the replaced set's runs to the new set.
