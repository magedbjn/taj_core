import frappe


def execute():
    """
    Preserve legacy Catering Center data during the Catering v7 model sync.

    Historical Catering data does not contain enough deterministic information
    to populate the new demand model safely.

    In particular:
    - legacy Buffet Company values are operational labels, not Clients;
    - legacy buffet names such as "Buffet 1" are reused across Centers;
    - legacy person quantities can represent different operational layers;
    - historical exceptions require explicit semantic migration.

    Therefore this patch intentionally does not create or infer:
    - Catering Clients;
    - Catering Buffet masters;
    - Center buffet base allocations;
    - attendance adjustments;
    - location splits.

    Existing legacy fields and child rows remain available for a later,
    separately verified migration.
    """

    if not frappe.db.exists("DocType", "Catering Center"):
        return

    # This is intentionally a preservation-only patch.
    # Model synchronization creates the new schema.
    # Historical operational data remains untouched until each mapping
    # can be proven deterministic.
    return
