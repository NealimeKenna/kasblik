from finance_forecast.importers.ing import import_ing_card_csv, import_ing_csv


def import_csv(database, file, filename):
    first_line = file.readline()
    file.seek(0)
    if "Card number" in first_line:
        import_ing_card_csv(database, file, filename)
    else:
        import_ing_csv(database, file)
