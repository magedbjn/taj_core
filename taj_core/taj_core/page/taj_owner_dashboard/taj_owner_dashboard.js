frappe.pages["taj-owner-dashboard"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({parent: wrapper, title: __("Owner Dashboard"), single_column: true});
    const root = $("<div class='taj-owner'></div>").appendTo(page.main)[0];
    function el(parent, tag, text, cls) {
        const node = document.createElement(tag);
        if (cls) node.className = cls;
        if (text != null) node.textContent = text;
        parent.append(node);
        return node;
    }
    function button(parent, text, action) {
        const b = el(parent, "button", text);
        b.type = "button";
        b.onclick = action;
        return b;
    }
    const fmt = n => Number(n).toLocaleString("en-US", {maximumFractionDigits: 3});
    const date = s => frappe.datetime.str_to_user(s);
    const bar = el(root, "div", null, "to-bar");
    const select = el(bar, "select");
    select.setAttribute("aria-label", __("Period"));
    for (const [value, label] of [["1", __("This Month")], ["3", __("Last 3 Months")],
        ["6", __("Last 6 Months")], ["year", __("This Year")], ["custom", __("Custom Range")]]) {
        el(select, "option", label).value = value;
    }
    select.value = "3";
    const range = el(bar, "div", null, "to-range");
    range.hidden = true;
    const inputs = [__("From Date"), __("To Date")].map(label => {
        const input = el(el(range, "label", label), "input");
        input.type = "date";
        return input;
    });
    const refresh = button(bar, __("Refresh"), load);
    const status = el(root, "div", null, "to-status");
    status.setAttribute("role", "status");
    const body = el(root, "div");
    let version = 0;
    select.onchange = () => {
        range.hidden = select.value !== "custom";
        if (range.hidden) load();
        else invalidate();
    };
    function invalidate() {
        version++;
        body.replaceChildren();
        refresh.disabled = false;
        status.textContent = __("Choose dates and press Refresh.");
    }
    inputs.forEach(input => input.oninput = invalidate);

    function render(data) {
        body.replaceChildren();
        const now = el(body, "section");
        el(now, "h3", __("Open now") + " · " + date(data.today));
        const live = el(now, "div", null, "to-grid");
        const period = el(body, "section");
        el(period, "h3", __("During the period") + " · " + date(data.start) + " – " + date(data.end));
        const past = el(period, "div", null, "to-grid");
        const details = el(body, "section", null, "to-detail");
        details.hidden = true;
        details.id = "taj-owner-details";
        let active;
        function close() {
            details.hidden = true;
            active.setAttribute("aria-expanded", "false");
            active.focus();
            active = null;
        }
        function card(parent, title, number, subtitle, heading, rows, note) {
            const b = button(parent, null, () => {
                if (active === b) return close();
                if (active) active.setAttribute("aria-expanded", "false");
                active = b;
                b.setAttribute("aria-expanded", "true");
                details.replaceChildren();
                details.hidden = false;
                const head = el(details, "div", null, "to-row");
                el(head, "h3", heading);
                const exit = button(head, __("Close"), close);
                if (note) el(details, "p", note);
                if (!rows.length) el(details, "p", __("No matching records"));
                let index = 0;
                function more() {
                    const end = Math.min(index + 5, rows.length);
                    for (; index < end; index++) {
                        const [name, value] = rows[index];
                        const row = el(details, "div", null, "to-row");
                        el(row, "bdi", name);
                        el(row, "span", value);
                    }
                    if (index < rows.length) {
                        const next = button(details, __("Show more"), () => { next.remove(); more(); });
                    }
                }
                more();
                exit.focus({preventScroll:true});
                details.scrollIntoView({block:"nearest"});
            });
            b.setAttribute("aria-expanded", "false");
            b.setAttribute("aria-controls", details.id);
            el(b, "span", title);
            el(b, "bdi", fmt(number), "to-number");
            el(b, "span", subtitle, "to-sub");
        }
        const quantities = rows => rows.map(([name, unit, n]) => [name, fmt(n) + " " + __(unit)]);
        const plans = data.plans.map(p => {
            const schedule = p.days ? date(p.start) + " – " + date(p.end) + " · " +
                __("{0} days", [p.days]) : __("Schedule incomplete");
            const progress = p.planned ? fmt(Math.floor(1000 * (1 - p.remaining / p.planned) + 1e-7) / 10) + "%" : "—";
            const fields = [__("Planned") + " " + fmt(p.planned), __("Produced") + " " + fmt(p.actual),
                __("Remaining") + " " + fmt(p.remaining), progress];
            if (p.excess) fields.push(__("Surplus") + " " + fmt(p.excess));
            if (p.late) fields.push(__("{0} days past schedule", [p.late]));
            return [p.name + "\n" + schedule, fields.join(" · ")];
        });
        const late = data.plans.filter(p => p.late).length;
        card(live, __("Open customer orders"), data.current, __("All dates"), __("Still to deliver"),
            quantities(data.pending), data.skip ? __("Orders without delivery tracking excluded from quantities: {0}", [data.skip]) : "");
        card(live, __("Pouches still planned"), data.remaining,
            __("Active plans: {0}", [plans.length]) + (late ? " · " + __("Overdue: {0}", [late]) : ""),
            __("Active pouch plans"), plans);
        card(past, __("Orders received"), data.new, __("Sales orders only"), __("Ordered items"), quantities(data.requested));
        card(past, __("Pouches produced"), data.produced, __("Finished items: {0}", [data.products.length]),
            __("Finished output"), quantities(data.products));
        if (data.review.length) el(body, "p", __("Excluded items to review: {0}", [data.review.join(", ")]), "to-warning");
    }
    async function load() {
        const token = ++version;
        body.replaceChildren();
        const args = {preset:select.value};
        if (select.value === "custom") {
            args.start = inputs[0].value;
            args.end = inputs[1].value;
            if (!args.start || !args.end || args.start > args.end) return invalidate();
        }
        refresh.disabled = true;
        status.textContent = __("Loading...");
        try {
            const result = await frappe.call({
                method:"taj_core.taj_core.page.taj_owner_dashboard.taj_owner_dashboard.overview",
                type:"GET", args
            });
            if (token !== version) return;
            const data = result.message;
            if (!data) throw new Error("No dashboard response");
            if (select.value !== "custom") {
                inputs[0].value = data.start;
                inputs[1].value = data.end;
            }
            inputs.forEach(input => input.max = data.today);
            render(data);
            status.textContent = "";
        } catch (error) {
            if (token === version) {
                body.replaceChildren();
                status.textContent = __("Unable to load the dashboard. Check access and try again.");
            }
        } finally {
            if (token === version) refresh.disabled = false;
        }
    }
    wrapper.refresh_owner = load;
};
frappe.pages["taj-owner-dashboard"].on_page_show = wrapper => wrapper.refresh_owner();
