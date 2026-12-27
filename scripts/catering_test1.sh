#!/usr/bin/env bash
# Run from frappe-bench after updating the feature branch. No Git writes.
set -euo pipefail
site=test1.com
app=apps/taj_core
[[ -d "sites/$site" && -x env/bin/python ]] || { echo "Run from the test1.com bench" >&2; exit 1; }
[[ "$(git -C "$app" branch --show-current)" == feature/catering ]] || { echo "Wrong branch" >&2; exit 1; }
[[ -z "$(git -C "$app" status --porcelain)" ]] || { echo "Local changes found" >&2; exit 1; }
git -C "$app" log -1 --oneline
bench --site "$site" list-apps
case "${1:-audit}" in
  update)
    bench --site "$site" backup --with-files
    bench --site "$site" migrate
    bench build --app taj_core
    bench --site "$site" clear-cache
    ;;
  audit) ;;
  tests)
    for module in test_catering_links test_purchase_issue_link; do
      bench --site "$site" run-tests --module "taj_core.catering.services.$module"
    done
    ;;
  *) echo "Usage: bash $0 [audit|update|tests]" >&2; exit 2 ;;
esac
bench --site "$site" execute taj_core.catering.services.link_audit.run
