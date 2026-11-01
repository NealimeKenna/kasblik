import calendar
from datetime import date


def add_months(day, months):
    month_index = day.year * 12 + day.month - 1 + months
    year, month = month_index // 12, month_index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def month_start(day, months_ahead=0):
    month_index = day.year * 12 + day.month - 1 + months_ahead
    return date(month_index // 12, month_index % 12 + 1, 1)
