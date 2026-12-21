from taj_core.catering.services.grouping_guard import validate_grouped_adjustments

from taj_core.catering.services.production_allocation import (
    build_production_allocation,
)


def calculate_grouped_production(
    demand,
    menu_name,
    service_period,
    meal_type,
    build_scopes,
    get_factors,
    calculate_menu,
    dish_adjustments=None,
):
    """
    Calculate one menu per production group.

    No database writes. Distribution and production
    remain separate until the plan is persisted.
    """

    validate_grouped_adjustments(dish_adjustments)

    allocation = build_production_allocation(demand)

    groups = allocation["production_groups"]

    if not groups:
        raise ValueError(
            "Effective persons must be greater than zero."
        )

    scopes = build_scopes(groups)

    rows = []

    for group in groups:
        persons = group["person_qty"]
        location = group["location"]

        factors = get_factors(
            location=location,
            buffet=None,
            row_persons=persons,
            scopes=scopes,
        )

        result = calculate_menu(
            menu_name=menu_name,
            person_qty=persons,
            service_period=service_period,
            meal_type=meal_type,
            dish_demand_factors=factors,
            service_location=location,
        )

        calculated = result.get("rows") or []

        if not calculated:
            raise ValueError(
                "No menu items for the selected service."
            )

        for row in calculated:
            rows.append(dict(
                row,
                production_group=group["production_group"],
                location=location,
                buffet=None,
            ))

    return {
        **allocation,
        "rows": rows,
    }
