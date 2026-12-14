# Taj dashboards and workspaces

Use this index when adding or reviewing a dashboard. Record the audience, route, source of each measure, filter scope and access rules. Keep operational links off the owner's screen.

| Audience | Entry point | Source |
| --- | --- | --- |
| Owner | [Owner Dashboard](../taj_core/taj_core/page/taj_owner_dashboard/) · /desk/taj-owner-dashboard | Sales Order, Stock Entry, Production Plan and Work Order |
| Production | [Production workspace](../taj_core/taj_manufacturing/workspace/production/production.json) | Operations and reports including Production Manager Smart |
| R&D | [Chef Dashboard](../taj_core/rnd/page/chef_dashboard/) | Product trials |
| Management and teams | [Taj workspace](../taj_core/taj_core/workspace/taj/taj.json) | Existing shortcuts |

Other workspace definitions in this app live under each module's workspace folder (Catering, Checklist, Company Documents, Engineering, PeopleOps, QC and RND).

## Owner Dashboard

Use a Desk account with Taj Owner Dashboard and existing read access to Company, Item, Sales Order, Stock Entry, Production Plan and Work Order. Assign no write rights for this view. The Page does not grant source permissions. Administrator can verify it before any role assignment. Scope is Taj Food Factory for Ready Meals, subject to user permissions. Restricted source access may narrow totals. Verify against an authorized company-wide account before relying on results.

- Open orders include submitted outstanding customer orders regardless of date, including on-hold orders. Exclude closed, completed and billing-only orders. Quantities are undelivered stock units per line. Orders without delivery tracking are flagged separately.
- New orders use submitted Sales Order transaction dates. Direct invoices, internal requests and deliveries are not separate orders. Quantities are grouped by item and stock unit.
- Output counts posted Manufacture finished rows in stock units, even in incubation. No transfers, repacks, preparation, intermediate operation counts or Ration Pack assembly. Pouch output requires Finished Goods, Ready To Eat or Ready To Cook membership. Review excluded FG codes and other finished units before expanding coverage.
- Active plans use top-level pouch rows. Pool duplicate item codes within a plan. Sum positive shortages by item. Surplus cannot fill a different item or plan. Progress is covered target divided by planned quantity. Schedule is inclusive calendar days from first planned line start to last linked work order end. Only report lateness when coverage and dates are available.
- Default period is the current calendar month to date plus two prior months. Only new orders and actual output respond to this filter. Active plans are lifetime totals. Custom periods end no later than today and cover at most 731 days.
- Use the site login language for translations. Arabic item names fall back to the standard name. Details display five rows at a time.

## Acceptance

On the isolated UAT bench deploy only this branch of taj_core, retaining the other installed revisions. Confirm the site migration, verify four cards, change periods, compare posted outputs and open plans with source data and check an account without the dashboard role. Do not grant System Manager to a viewer. To withdraw access remove the dashboard role from pilot users. To roll back code redeploy the recorded prior revision. Check Page and Role metadata separately after rollback. No transaction data is written by the dashboard.
