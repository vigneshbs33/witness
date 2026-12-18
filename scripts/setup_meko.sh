#!/usr/bin/env sh
# Install open source Meko (Apache-2.0, one binary, no account) and print the values
# Witness needs.
set -eu

if ! command -v meko >/dev/null 2>&1; then
  curl -fsSL https://mekodata.ai/install.sh | sh -s -- --non-interactive --no-service
  export PATH="$HOME/.local/bin:$PATH"
fi

meko start || true
meko status || true

printf '\nWitness needs two values:\n'
meko agent connect | sed -n 's/^  URL      /  WITNESS_MEKO_URL=/p; s/^  Token    /  WITNESS_MEKO_TOKEN=/p'
printf '\nThen: witness init --store meko --meko-url "$WITNESS_MEKO_URL" --token "$WITNESS_MEKO_TOKEN"\n'
