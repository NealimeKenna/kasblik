import csv
import sys

from kasblik.importers import ing, rabobank

IMPORTERS = [*ing.IMPORTERS, *rabobank.IMPORTERS]


def decode_csv(content):
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252")


def import_csv(database, file, filename):
    first_line = file.readline()
    file.seek(0)
    importer = next((importer for importer in IMPORTERS if importer.matches(first_line)), None)
    if importer is None:
        sys.exit(f"this CSV isn't a supported format. Supported: {', '.join(importer.name for importer in IMPORTERS)}")
    importer.run(database, list(csv.DictReader(file, delimiter=importer.delimiter)), filename)
