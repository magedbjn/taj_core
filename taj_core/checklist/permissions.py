import frappe

QC_REVIEW_ROLES = {"QC User", "Quality Manager"}
DEPARTMENT_REASSIGN_ROLE = "Checklist Department Reassign"

DEFAULT_MANAGER_ROLES = {
    "Checklist Manager",
    "System Manager",
    "IT Manager",
}


def _get_roles_from_settings():
    roles = set(DEFAULT_MANAGER_ROLES)

    if frappe.db.exists("DocType", "Checklist Settings"):
        try:
            doc = frappe.get_single("Checklist Settings")
            extra = getattr(doc, "manager_roles", "") or ""
            roles.update({r.strip() for r in extra.splitlines() if r and r.strip()})
        except Exception:
            pass

    return roles


def is_checklist_manager(user=None):
    user = user or frappe.session.user
    roles = set(frappe.get_roles(user))
    return bool(_get_roles_from_settings().intersection(roles))


def _get_user_departments(user=None):
    user = user or frappe.session.user

    if not frappe.db.exists("DocType", "Employee"):
        return set()

    employees = frappe.get_all(
        "Employee",
        filters={"user_id": user, "status": "Active"},
        pluck="department",
    )
    return {d for d in employees if d}


def checklist_user_belongs_to_department(doc, user=None):
    user = user or frappe.session.user
    department = getattr(doc, "department", None)

    if not department:
        return False

    return department in _get_user_departments(user)


def get_reassignment_departments(user):
    if DEPARTMENT_REASSIGN_ROLE not in frappe.get_roles(user):
        return set()
    return _get_user_departments(user)


def can_reassign_checklist_in_department(doc, user):
    return (
        doc.docstatus == 0
        and doc.status not in ("Completed", "Auto Closed")
        and doc.department in get_reassignment_departments(user)
    )


def get_checklist_execution_group(doc):
    schedule = doc.get("schedule")
    if not schedule or not frappe.db.has_column("Checklist Schedule", "execution_user_group"):
        return None
    return frappe.db.get_value("Checklist Schedule", schedule, "execution_user_group")


def is_enabled_execution_member(group, user):
    if user in ("Guest", "Administrator"):
        return False
    return bool(
        frappe.db.exists("User", {"name": user, "enabled": 1, "user_type": "System User"})
        and frappe.db.exists("User Group Member", {
            "parent": group, "parenttype": "User Group",
            "parentfield": "user_group_members", "user": user,
        })
    )


def checklist_user_is_in_execution_scope(doc, user):
    group = get_checklist_execution_group(doc)
    if group:
        return is_enabled_execution_member(group, user)
    if doc.get("assignment_type") == "Any User in Department":
        return checklist_user_belongs_to_department(doc, user)
    return True


def is_qc_reviewer(user=None):
    user = user or frappe.session.user
    return user == "Administrator" or bool(QC_REVIEW_ROLES.intersection(frappe.get_roles(user)))


def _qc_answer_condition():
    return (
        "`tabChecklist Answer`.`qc_review_enabled` = 1 "
        "AND `tabChecklist Answer`.`docstatus` = 1 "
        "AND `tabChecklist Answer`.`status` = 'Completed'"
    )


def checklist_answer_has_permission(doc, user=None, permission_type=None, ptype=None):
    user = user or frappe.session.user
    permission_type = ptype or permission_type

    if is_checklist_manager(user):
        return True

    if (
        permission_type in (None, "read", "select", "print")
        and getattr(doc, "qc_review_enabled", 0)
        and doc.docstatus == 1
        and doc.status == "Completed"
        and is_qc_reviewer(user)
    ):
        return True

    if permission_type in (None, "read", "select") and can_reassign_checklist_in_department(doc, user):
        return True

    assignment_type = getattr(doc, "assignment_type", None)
    assigned_user = getattr(doc, "assigned_user", None)
    answer_by = getattr(doc, "answer_by", None)
    taken_by = getattr(doc, "taken_by", None)
    if permission_type == "create":
        return False

    if not checklist_user_is_in_execution_scope(doc, user):
        return False

    if assignment_type == "Specific User":
        if permission_type in ("write", "submit"):
            return assigned_user == user and (not taken_by or taken_by == user)
        return assigned_user == user or answer_by == user or taken_by == user

    if assignment_type == "Any User in Department":
        return (
            (not taken_by)
            or taken_by == user
            or (
                permission_type not in ("write", "submit")
                and (answer_by == user or assigned_user == user)
            )
        )
    return False


def checklist_answer_query_conditions(user=None):
    user = user or frappe.session.user

    if is_checklist_manager(user):
        return ""

    user_escaped = frappe.db.escape(user)
    departments = list(_get_user_departments(user))
    if departments:
        dept_sql = ", ".join(frappe.db.escape(d) for d in departments)
        dept_clause = f"`tabChecklist Answer`.`department` IN ({dept_sql})"
    else:
        dept_clause = "1 = 0"

    qc_clause = f"OR ({_qc_answer_condition()})" if is_qc_reviewer(user) else ""

    reassign_clause = ""
    if departments and DEPARTMENT_REASSIGN_ROLE in frappe.get_roles(user):
        reassign_clause = (
            f"OR ({dept_clause} AND `tabChecklist Answer`.`docstatus` = 0 "
            "AND `tabChecklist Answer`.`status` NOT IN ('Completed', 'Auto Closed'))"
        )

    group_exists = ""
    member_exists = ""
    if frappe.db.has_column("Checklist Schedule", "execution_user_group"):
        scoped_schedule = """
            FROM `tabChecklist Schedule` schedule
            WHERE schedule.name = `tabChecklist Answer`.schedule
              AND IFNULL(schedule.execution_user_group, '') != ''
        """
        group_exists = f"EXISTS (SELECT 1 {scoped_schedule})"
        member_exists = f"""
            EXISTS (
                SELECT 1 {scoped_schedule}
                  AND EXISTS (
                      SELECT 1 FROM `tabUser Group Member` gm
                      JOIN `tabUser` account ON account.name = gm.user
                      WHERE gm.parent = schedule.execution_user_group
                        AND gm.parenttype = 'User Group'
                        AND gm.parentfield = 'user_group_members'
                        AND account.name = {user_escaped}
                        AND account.enabled = 1 AND account.user_type = 'System User'
                  )
            )
        """
    scope_clause = f"(NOT ({group_exists}) OR ({member_exists}))" if group_exists else "1 = 1"
    team_clause = f"({dept_clause} OR ({member_exists}))" if member_exists else dept_clause

    return f"""
        (
          ({scope_clause} AND (
            (
                `tabChecklist Answer`.`assignment_type` = 'Specific User'
                AND `tabChecklist Answer`.`assigned_user` = {user_escaped}
            )
            OR (
                `tabChecklist Answer`.`assignment_type` = 'Any User in Department'
                AND {team_clause}
                AND (
                    ifnull(`tabChecklist Answer`.`taken_by`, '') = ''
                    OR `tabChecklist Answer`.`taken_by` = {user_escaped}
                    OR ifnull(`tabChecklist Answer`.`answer_by`, '') = {user_escaped}
                )
            )
            OR ifnull(`tabChecklist Answer`.`answer_by`, '') = {user_escaped}
            OR ifnull(`tabChecklist Answer`.`taken_by`, '') = {user_escaped}
          ))
            {qc_clause}
            {reassign_clause}
        )
    """

def checklist_qc_review_query_conditions(user=None):
    if not is_qc_reviewer(user):
        return "1 = 0"
    return (
        "EXISTS (SELECT 1 FROM `tabChecklist Answer` "
        "WHERE `tabChecklist Answer`.`name` = `tabChecklist QC Review`.`checklist_answer` "
        f"AND {_qc_answer_condition()})"
    )


def checklist_qc_review_has_permission(doc, user=None, ptype=None):
    if not is_qc_reviewer(user):
        return False
    if ptype == "create" and not doc.checklist_answer:
        return True
    if not doc.checklist_answer:
        return False
    return frappe.has_permission(
        "Checklist Answer", "read", doc=doc.checklist_answer, user=user
    )


def checklist_action_has_permission(doc, user=None, permission_type=None):
    user = user or frappe.session.user

    if permission_type in ("create", "delete"):
        return False

    if is_checklist_manager(user):
        return True

    departments = _get_user_departments(user)
    responsible = (
        getattr(doc, "responsible_user", None) == user
        or getattr(doc, "responsible_department", None) in departments
    )
    verifier = (
        getattr(doc, "verification_user", None) == user
        or getattr(doc, "verification_department", None) in departments
    )

    if responsible or verifier:
        return True

    if permission_type in (None, "read", "print", "email"):
        return getattr(doc, "owner", None) == user

    return False


def checklist_action_query_conditions(user=None):
    user = user or frappe.session.user

    if is_checklist_manager(user):
        return ""

    user_escaped = frappe.db.escape(user)
    departments = list(_get_user_departments(user))
    if departments:
        dept_sql = ", ".join(frappe.db.escape(d) for d in departments)
        responsible_dept = f"`tabChecklist Action`.`responsible_department` IN ({dept_sql})"
        verification_dept = f"`tabChecklist Action`.`verification_department` IN ({dept_sql})"
    else:
        responsible_dept = "1 = 0"
        verification_dept = "1 = 0"

    return f"""
        (
            `tabChecklist Action`.`owner` = {user_escaped}
            OR `tabChecklist Action`.`responsible_user` = {user_escaped}
            OR `tabChecklist Action`.`verification_user` = {user_escaped}
            OR {responsible_dept}
            OR {verification_dept}
        )
    """
