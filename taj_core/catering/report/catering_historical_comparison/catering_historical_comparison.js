frappe.query_reports["Catering Historical Comparison"] = {filters: [
    {fieldname: "item", label: __("Item"), fieldtype: "Link", options: "Item", reqd: 1},
    {fieldname: "uom", label: __("UOM"), fieldtype: "Link", options: "UOM", reqd: 1},
    {fieldname: "season_type", label: __("Season Type"), fieldtype: "Select", options: "\nHajj\nRamadan\nContract\nCustom"}
]};
