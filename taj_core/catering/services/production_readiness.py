REQUIRED_COLUMNS = {
    "Catering Production Plan": (
        "demand_mode",
        "center_name_snapshot",
        "center_color_snapshot",
    ),
    "Catering Production Plan Item": (
        "production_group",
        "purchase_rule_snapshot",
        "batch_display",
    ),
    "Catering Dish Material": (
        "recipe_load_conversion_factor",
        "recipe_load_conversion_uom",
    ),
    "Catering Production Distribution": (
        "production_group",
        "client",
        "buffet",
        "location",
        "person_qty",
        "raw_person_qty",
        "client_name_snapshot",
        "buffet_name_snapshot",
        "location_name_snapshot",
    ),
}


def missing_production_schema(
    exists,
    has_column,
    get_meta,
):
    missing = []

    for dt, fields in REQUIRED_COLUMNS.items():
        if not exists("DocType", dt):
            missing.append(dt)
            continue

        meta = get_meta(dt)

        for field in fields:
            if (
                not meta.has_field(field)
                or not has_column(dt, field)
            ):
                missing.append(dt + "." + field)

    if exists("DocType", "Catering Production Plan"):
        meta = get_meta("Catering Production Plan")

        field = meta.get_field("distribution_details")

        if (
            not field
            or field.fieldtype != "Table"
            or field.options != "Catering Production Distribution"
        ):
            missing.append(
                "Catering Production Plan.distribution_details"
            )

    return missing
