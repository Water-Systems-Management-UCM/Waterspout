"""
	Adds a calibration set (for example, another reference year) to an existing
	model area, alongside its current calibration sets, and creates a base case
	model run for it. Existing calibration sets and model runs are left alone.

	The CSV is checked before anything is written: every region (g) and crop (i)
	must already exist in the model area, the columns the model needs must be
	present, region/crop pairs can't repeat, and any status column must be GOOD.
"""

import csv
import logging
import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from waterspout_api.load.core import load_input_data_set, create_base_case
from waterspout_api import models

from Waterspout.settings import BASE_DIR

log = logging.getLogger(__name__)

REQUIRED_COLUMNS = ["g", "i", "p", "y", "xland", "xwater", "omegaland", "omegasupply", "omegalabor", "omegawater",
					"pc", "sigma", "theta", "pimarginal", "rho", "betaland", "betawater", "betasupply", "betalabor",
					"tau", "gamma", "delta"]


def check_calibration_file(csv_file, model_area):
	with open(csv_file, 'r') as csv_data:
		reader = csv.DictReader(csv_data)
		rows = list(reader)
		columns = reader.fieldnames or []

	problems = []
	missing_columns = [column for column in REQUIRED_COLUMNS if column not in columns]
	if missing_columns:
		problems.append(f"missing columns: {', '.join(missing_columns)}")
		return rows, problems  # the checks below need the g and i columns

	region_ids = set(model_area.region_set.values_list("internal_id", flat=True))
	crop_codes = set(models.Crop.objects.filter(model_area=model_area).values_list("crop_code", flat=True))

	unknown_regions = sorted({row["g"] for row in rows} - region_ids)
	if unknown_regions:
		problems.append(f"regions not in this model area: {', '.join(unknown_regions)}")
	unknown_crops = sorted({row["i"] for row in rows} - crop_codes)
	if unknown_crops:
		problems.append(f"crops not in this model area: {', '.join(unknown_crops)}")

	pairs = [(row["g"], row["i"]) for row in rows]
	duplicates = sorted({pair for pair in pairs if pairs.count(pair) > 1})
	if duplicates:
		problems.append(f"repeated region/crop rows: {duplicates}")

	if "status" in columns:
		not_good = [(row["g"], row["i"], row["status"]) for row in rows if row["status"] != "GOOD"]
		if not_good:
			problems.append(f"rows whose calibration status isn't GOOD: {not_good}")

	empty = [(row["g"], row["i"], column) for row in rows for column in REQUIRED_COLUMNS if row[column] in ("", None)]
	if empty:
		problems.append(f"empty values: {empty[:20]}{' ...' if len(empty) > 20 else ''}")

	return rows, problems


class Command(BaseCommand):
	help = 'Adds a calibration set (e.g. another reference year) to a model area and creates its base case. Relative paths are read from waterspout_api/data'

	def add_arguments(self, parser):
		parser.add_argument('--model_area_id', type=int, dest="model_area_id", required=True)
		parser.add_argument('--calibration_file', type=str, dest="calibration_file", required=True)
		parser.add_argument('--years', type=str, dest="years", required=True, help="Comma separated, e.g. 2021")
		parser.add_argument('--name', type=str, dest="name", default=None, help="Label shown in the year selector, e.g. '2021 (provisional)'")
		parser.add_argument('--no_base_case', action='store_true', dest="no_base_case", help="Don't create a base case model run")
		parser.add_argument('--check_only', action='store_true', dest="check_only", help="Check the file and stop without loading anything")

	def handle(self, *args, **options):
		model_area = models.ModelArea.objects.get(id=options["model_area_id"])
		csv_file = os.path.join(BASE_DIR, "waterspout_api", "data", options["calibration_file"])  # absolute paths are kept as they are
		years = [year.strip() for year in options["years"].split(",") if year.strip()]
		if not years:
			raise CommandError("--years needs at least one year")

		rows, problems = check_calibration_file(csv_file, model_area)
		if problems:
			raise CommandError(f"Not loading {csv_file}:\n  " + "\n  ".join(problems))
		log.info(f"{csv_file} passed checks: {len(rows)} rows, {len({row['g'] for row in rows})} regions")
		if options["check_only"]:
			return

		with transaction.atomic():  # if anything fails, don't leave a partial calibration set behind
			calibration_set = load_input_data_set(csv_file, model_area=model_area, years=years,
												  set_model=models.CalibrationSet,
												  item_model=models.CalibratedParameter,
												  set_lookup="calibration_set")
			calibration_set.name = options["name"]
			calibration_set.save()

			loaded = calibration_set.calibration_set.count()
			if loaded != len(rows):
				raise CommandError(f"Loaded {loaded} of {len(rows)} rows - rolling back")

			if not options["no_base_case"]:
				label = options["name"] or ",".join(years)
				create_base_case(organization=model_area.organization,
								 calibration_set=calibration_set,
								 rainfall_set=model_area.rainfall_data.first(),
								 name=f"Base Case - {label}")

		log.info(f"Added calibration set {calibration_set.id} ({options['name'] or ','.join(years)}) with {loaded} rows "
				 f"to model area {model_area.id} ({model_area.name})")
