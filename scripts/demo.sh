#!/usr/bin/env sh
# The offline demo: no Meko account, no model key, no network.
# Copies the fixture repository, drives two agents through the gate, and shows one
# revocation. Set WITNESS_STORE=meko WITNESS_MEKO_URL=... WITNESS_MEKO_TOKEN=... to run
# the same script against a real Meko datapack.
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
demo="${WITNESS_DEMO_DIR:-/tmp/witness-demo}/invoicer"
store="${WITNESS_STORE:-local}"

rm -rf "$(dirname "$demo")"
mkdir -p "$(dirname "$demo")"
cp -r "$here/fixtures/invoicer" "$demo"
cd "$demo"
git init -q
git config user.email demo@witness.local
git config user.name "Witness Demo"
git add -A
git commit -qm "initial invoicer"

export PYTHONPATH="$here"
w() { python3 -m witness.cli --root "$demo" "$@"; }

say() { printf '\n\033[1m== %s\033[0m\n' "$1"; }

say "init ($store store)"
if [ "$store" = "meko" ]; then
  : "${WITNESS_MEKO_URL:=http://127.0.0.1:7777/mcp}"
  : "${WITNESS_MEKO_TOKEN:?set WITNESS_MEKO_TOKEN (meko agent connect prints it)}"
  w init --store meko --meko-url "$WITNESS_MEKO_URL" --token "$WITNESS_MEKO_TOKEN" --datapack witness-demo
else
  w init --store local
fi

say "rules the code already satisfies"
w propose --text "Money is Decimal, never float." \
          --check "python3 -m unittest tests.test_money -q" --agent design-agent
w propose --text "Every public function and class has a docstring." \
          --check "python3 -m unittest tests.test_docstrings -q" --agent design-agent
w propose --text "Tax is charged on the subtotal, rounded half up to two places." \
          --check "python3 -m unittest tests.test_tax -q" --agent design-agent

for rule in R-001 R-002 R-003; do
  w prove "$rule" --agent gate >/dev/null
  w share "$rule" --agent gate | tail -1
done

say "a rule for work that does not exist yet (design handoff)"
w propose --text "Discounts come off the subtotal before tax and never make a total negative." \
          --check "python3 -m unittest tests.test_discount -q" --agent design-agent

say "agent two implements it, with the shared rules served to it"
w run --agent replay --recording "$here/fixtures/recordings/discount.json" \
      --task "Add discount codes to invoicer: a code takes a percentage off the subtotal before tax, and never makes a total negative."

git add -A
git commit -qm "add discount codes (agent two)"

say "the new rule is proven by the code that landed, then shared"
w prove R-004 --agent gate | tail -3
w share R-004 --agent gate | tail -1

say "what the next agent is handed"
w serve --agent codex

say "drift: an agent adds a public function with no docstring"
w run --agent replay --recording "$here/fixtures/recordings/drift-undocumented.json" \
      --task "Add a reporting module that summarises invoices." || true

git add -A
git commit -qm "add reporting module (drift: undocumented public function)"

say "what the next agent is handed now"
w serve --agent codex

say "status"
w status

say "the revoked rule's history"
w trace R-002
