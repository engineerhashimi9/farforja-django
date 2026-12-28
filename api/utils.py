def record_data(record):
    if record is None:
        return None
    result = {}
    for field in record._meta.concrete_fields:
        result[field.attname] = getattr(record, field.attname)
    return result


def records_data(records):
    return [record_data(row) for row in records]


def selected_fields(record, field_names):
    data = record_data(record)
    return {name: data[name] for name in field_names}


def bool_value(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes", "on"}


def next_number(queryset, field_name, prefix=""):
    max_num = 0
    for value in queryset.values_list(field_name, flat=True):
        raw = str(value or "")
        if prefix and raw.startswith(prefix):
            raw = raw[len(prefix):]
        if raw.isdigit():
            max_num = max(max_num, int(raw))
    return f"{prefix}{max_num + 1}"
