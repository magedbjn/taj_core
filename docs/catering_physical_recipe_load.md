# Catering v16 — physical recipe load (UAT)

Scope: feature/catering, based on 1924c0a. No ERPNext/Frappe standard
DocType custom fields and no link to standard Workstation. Production Profile
continues using its configured station default. The independent Catering
Workstation retains optional legacy defaults; a dish-specific capacity wins
and must specify both quantity and UOM. Disabled stations remain blocked.

## Setup on test1.com

1. Enable independent Catering Workstation Kettle. Set its default only if useful.
2. Catering Dish: Batch Cook, Total Recipe Load, Kettle, Capacity / Run 300,
   Load UOM Kg. Fill time/temperature as approved.
3. Recipe / Materials: Chicken 0.300 Kg / 1 Person; Sauce 0.100 Pouch / 1 Person.
   Example only: standard Item UOM conversion 1 Pouch = 2 Kg, 1 Basket =
   56 Pouch. If the Item does not contain the verified physical load conversion,
   use the existing recipe Load Conversion Factor and Load Conversion UOM.
   Missing or invalid physical conversions block calculation.
4. Output UOM Chafing Dish. Enter approved input load represented by one
   container (example 10 Kg; not an assumed cooked weight).
5. Preview and generate draft Production Plan for 600 and 601 people.

Expected at 600: 1 run, 180 Kg chicken, 60 Pouch sauce, 300 Kg input,
1 Basket + 4 Pouch, estimated 30 Chafing Dish at the illustrative yield.
At 601: 2 runs with 600 and 1 person; sauce 60 + 1 Pouch and every run <= 300 Kg.
Per-run quantity is the exact executable material quantity, not rounded carton
receiving quantity or average across runs. Full packages are rounded up per
cycle; purchasing/issue quantities derive from that actual production.
Configured purchase/issue rounding is raised with a warning if it would
understate required actual material. Output total uses the configured yield
across all runs; per-full-run output is a separate estimate. No unknown yield
or weight is invented. Review item weights, portions, yield, and packaging
with kitchen staff before using live planning.

Heat / Reheat can also set capacity 60 Pouch and handling 56 Pouch per Basket;
the first run prints 1 Basket + 4 Pouch.

## Verification and release

Isolated mocked Frappe unit tests: test_physical_recipe_load (8 cases).
Python compile, JS syntax and git diff check. In the actual test1.com Frappe v16
bench, migrate/clear-cache/build, run the test module and review historical
Full Batch, Main Material Output, Total Recipe Load, heat/steam, stock issue,
purchase and printed Production Sheet. Historical mixed-load averages and
negative loose-pouch notation are intentionally superseded only in the new
physical-load/individual-pouch flow. Existing approved plans are not modified.
No live bench, browser or production data was available in this execution.
Back up site; revert this commit and migrate if UAT fails, then regenerate
only draft plans under the old calculation rules.
