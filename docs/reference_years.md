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

## Replacing a year
`replace_calibration_set --calib_set_id <id> --new_data <csv> --years <year>` loads the new file, moves that set's model
runs (including its base case) to it, marks them to rerun and deletes the old set, all in one transaction. The new set
keeps the old set's name. It gets a new id, so replacing an area's first set changes which set is the default unless
it's replaced before other sets are added.

Calibration rows must be unique per crop, region and year. Leave out a `year` column in calibration CSVs (the set
records its years); with one, replacing a set for the same year fails against the old set's rows.

## Deploying
1. Run `python manage.py migrate` (migration `0061_calibrationset_name`). Without it every API call fails with
   `no such column: waterspout_api_calibrationset.name`.
2. Replace or relabel existing sets first, then add the other years with `add_calibration_set`.

For SLDMWA (prod area 25), using the data team's calibrations (converted to this layout; see below):
1. Replace set 19 (2020 data labelled 2024) with the data team's 2020 file using `replace_calibration_set`, then set
   its `years`/`name` to 2020 and rename its base run `Base Case - 2020`. Its runs rerun on the new data.
2. Add 2014, 2016, 2018, 2019, 2021, 2022 and 2023 with `add_calibration_set` (no "provisional" names).

The data team's files (April 2026 run) need converting first: rename region->g, crop->i, omegasupplies->omegasupply,
betasupplies->betasupply, xwater_unit->xwater; set pc = p and pimarginal = mprof; and set omegawater to
omegawater_unit ($/acre-ft). Loaded with the per-acre omegawater, base cases come out about 18% short on acreage.
Those files use sigma 0.17; under large yield cuts (e.g. all yields -15%) most acreage drops out, unlike sigma 0.4.

## Other changes
`replace_calibration_set` filtered model runs on a `model_area` field that `ModelRun` doesn't have, so it crashed after
loading the new set. It now moves only the replaced set's runs to the new set, and a failed load no longer leaves an
empty calibration set behind.
