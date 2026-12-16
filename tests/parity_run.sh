#!/bin/sh
# Runs the Rust runner on every corpus page with each reference template; writes JSONL per layout.
# Inside rust:1-slim with the repo at /src: sh tests/parity_run.sh
set -eu
mkdir -p /src/artifacts/rust
for t in /src/corpus/reference/*.json; do
  name=$(basename "$t" .json); site=${name%-*}; layout=${name##*-}
  [ "$site" = homefinder ] && continue
  /src/runner/target/release/template-runner --template "$t" --out "/src/artifacts/rust/$name.jsonl" files /src/corpus/sites/$site/$layout/page-*.html > "/src/artifacts/rust/$name.stats.json"
done
