# TAJ Core - Changelog

## [Unreleased]

### Added
- Add shared Menu A5 printing for Ration Pack BOMs and Work Orders, with editable expiry suggestions from linked batch evidence and standard source-document print permissions.
- Department managers can reassign open checklists to eligible users in their own department without requiring global Checklist administration.
- Add separate printable Checklist views for shift use, audit evidence and contractor staffing readiness.
- Optional post-completion Quality review on Checklist Answer, with reviewer, timestamp and an optional question or photo.
- Quality-only questions can be reserved for the reviewer, and issue observations can open a linked Non Conformance.
- Pick List Receiving: QR scanning, multi-list receiving, item-level confirmation, and controlled Stock Entry transfers for manufacturing Pick Lists.
- Stock Settings: configurable receiving-transfer switch, restricted to the test environment during validation.
- Arabic translations for the Pick List Receiving interface.

### Changed
- Simplify Menu A5 printing under Taj with an optional editable expiry date and no confirmation dialog.
- Reorganized Checklist Answer into tabs for the inspection, quality reviews, and timing and audit details.
- Nutrition Facts Ar (10x7): display "الوزن الصافي: <weight> جم" and "القيم الغذائية لكل: <weight> جم" using the actual Item package weight; retain the per-100-g fallback.
- Nutrition Facts Ar (10x7): round displayed calories and nutrient quantities to whole numbers using HALF_UP (0.5 rounds upward) after applying package weight.
- Nutrition Facts Ar (10x7): use a shared SFDA/GSO 2233:2021 daily-value reference for the printed, rounded quantities: total fat 70 g, saturated fat 20 g, sodium 2400 mg, carbohydrates 260 g, cholesterol 300 mg, fiber 28 g, protein 50 g, and added sugars 50 g; leave the percentage for total sugars blank.

### Fixed
- Fix Menu A5 overflow by automatically adjusting item font sizes and row spacing to fit a single A5 page when printing from the Taj menu.
- Checklist User immediately shows the completed inspection and removes the submit action after successful submission.
- Load Checklist User cards with read-only requests and save pending answers before switching between inspections.
- Checklist task cards show the task, its location and status. Open a card to see the questions and other details.
- Worker checks distinguish attendance from inspection passes and report a shortage when too few present workers have passed.
- Checklist schedules can restrict execution to a designated user group. Shared task access and reassignment respect group membership, and concurrent updates are serialized on the inspection record. Reassigning or releasing a started inspection preserves its answers without claiming the record for the person changing the assignment.
- Checklist templates can be saved without an assignee when assignment is managed by Checklist Schedule.
- Checklist answers that are blank or not applicable no longer log a pass observation against open actions.
- Checklist User cards show the question count stored on each inspection.
- Allow Item and Variant printing when Less Than 1 rules exist.
- Display the literal phrase "أقل من ١ جم" or "أقل من ١ ملجم" for selected nutrients, without scaling or calculating their daily-value percentage.
- Continue scaling other nutrients by package weight.

## [26.12.07] - 2026-12-07

### Fixed
- Preserve actual purchasing Brand for tracked Items through the v16 Item refresh and Link validation, using the native Brand field.
- Inherit and lock ordered/required Brand, require the physical Brand when receiving unrestricted orders, and validate source rows, accepted/rejected bundles, invoices and returns.
- Bind new Batches to a verified Brand, reject mixed-Brand bundles and ambiguous automatic Batch creation, and protect historical Batch Brand identity.
- Include an explicit, checksum-guarded deployment of the three existing Purchase Receipt expiry Server Scripts to cover rejected quantities and both accepted/rejected Batches. No automatic migration or new Server Script records.

### Validation
- test1.com: 38 passed in Round 2; case 35 was revised to require safe refusal under the existing one-Batch-per-row expiry policy. Round 3: 12/12 passed after the expiry fix. Counts matched after rollback.
- Seven historical unbranded Batches had no positive stock in the sampled Item audit. Browser lock/receiving-user permission UAT and full post-fix regression remain pending; no claim of universal coverage.
- Deploy database changes separately after the code update with `bench --site SITE execute taj_core.brand.purchase_expiry_release_26_12_07.apply --kwargs '{"expected_site":"SITE"}'`. Replace SITE with the actual target site. The deployment refuses divergent script sources and backs up existing scripts. Do not bypass a checksum failure.
- Unrelated local Pick List work is not included.
