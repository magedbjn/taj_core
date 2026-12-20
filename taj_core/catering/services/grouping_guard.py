def validate_grouped_adjustments(adjustments):
    """
    Temporary fail-closed protection.

    Buffet-specific adjustments must not disappear
    when production is grouped by location.
    """

    for row in adjustments or []:
        if row.get("buffet"):
            raise ValueError(
                "Buffet-specific dish adjustments require "
                "a separate compatible production group."
            )

    return True
