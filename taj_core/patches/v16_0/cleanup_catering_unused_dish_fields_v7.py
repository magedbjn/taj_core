"""Retired destructive Catering V7 cleanup. Preserve legacy records and schema.

Do not remove legacy tables, columns or print formats until a verified
migration and explicit retirement decision exist. Previously applied patches
cannot restore deleted data.
"""


def execute():
    # Keep the patch identity for compatibility with existing Patch Logs.
    return
