import csv
import sys

from finance_forecast.importers import ing

IMPORTERS = [*ing.IMPORTERS]


def import_csv(database, file, filename):
    first_line = file.readline()
    file.seek(0)
    importer = next((importer for importer in IMPORTERS if importer.matches(first_line)), None)
    if importer is None:
        sys.exit(f"this CSV isn't a supported format. Supported: {', '.join(importer.name for importer in IMPORTERS)}")
    importer.run(database, list(csv.DictReader(file, delimiter=importer.delimiter)), filename)
