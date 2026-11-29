#!/usr/bin/env bash
# PreToolUse/Bash guard for secret handling (see "Secrets in Commands" in
# CLAUDE.md). A tripwire for accidental leaks, not a sandbox: eval, scripts or
# sh -c "$(...)" get past it.
#
# Self-test: op-guard.sh --test
set -euo pipefail

# Prints "deny|ask<TAB>reason" for a bad command, nothing otherwise.
check() {
  local cmd=$1
  if grep -Eq '(^|[^[:alnum:]_-])op[[:space:]]+read([[:space:]]|$)' <<<"$cmd"; then
    printf 'deny\t%s' 'op read prints the secret to stdout. Use `op run -- cmd` with an op:// env var instead.'
  elif grep -Eq -- '--no-masking|(^|[^[:alnum:]_-])op[[:space:]]+item[[:space:]]+get[[:space:]].*--(reveal|otp)' <<<"$cmd"; then
    printf 'deny\t%s' 'This unmasks a secret. op item get is for metadata only; pass secrets via `op run`.'
  elif grep -Eq '(^|[^[:alnum:]_-])op[[:space:]]+inject([[:space:]]|$)' <<<"$cmd" &&
       ! grep -Eq -- '(^|[[:space:]])(-o|--out-file)([[:space:]=]|$)' <<<"$cmd"; then
    printf 'deny\t%s' 'op inject without -o writes the secret to stdout. Use `op inject -i tpl -o file`.'
  elif grep -Eq '(^|[^[:alnum:]_-])((ghp|gho|ghs|ghu)_[[:alnum:]]{20,}|github_pat_[[:alnum:]_]{20,}|sk-[[:alnum:]_-]{20,}|AKIA[0-9A-Z]{16}|xox[abprs]-[[:alnum:]-]{10,})|-----BEGIN [A-Z ]*PRIVATE KEY' <<<"$cmd"; then
    printf 'deny\t%s' 'Command contains what looks like a raw API token or private key. Store it in 1Password and pass it via `op run`. If it is real, it now needs rotation.'
  elif grep -Eq '[[:alpha:]][[:alnum:]+.-]*://[^/[:space:]:@]+:[^/[:space:]@]+@' <<<"$cmd"; then
    printf 'ask\t%s' 'Command has credentials in a URL (user:pass@host), which ends up in argv and the transcript. Allow only if it is a placeholder.'
  fi
}

if [[ ${1:-} == --test ]]; then
  fail=0
  expect() {
    local want=$1 cmd=$2 got
    got=$(check "$cmd" | cut -f1)
    [[ $got == "$want" ]] || { echo "FAIL: want '${want:-none}' got '${got:-none}': $cmd"; fail=1; }
  }
  expect deny 'op read op://vault/item/pw'
  expect deny 'echo x && op read "op://v/i/f" | psql'
  expect deny 'op item get Foo --fields password --reveal'
  expect deny 'op item get Foo --otp'
  expect deny 'op run --no-masking -- env'
  expect deny 'op inject -i tpl'
  expect deny 'cat tpl | op inject'
  expect deny 'curl -H "Authorization: token ghp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" api'
  expect deny 'export ANTHROPIC_API_KEY=sk-ant-api03-aaaaaaaaaaaaaaaaaaaaaaaa'
  expect deny 'aws configure set aws_access_key_id AKIAAAAAAAAAAAAAAAAA'
  expect deny 'printf -- "-----BEGIN OPENSSH PRIVATE KEY-----" > k'
  expect ask  'psql postgres://user:hunter2@db/app'
  expect ''   'lsblk-aaaaaaaaaaaaaaaaaaaaaaaaaa; ls --disk-aaaaaaaaaaaaaaaaaaaaaaa'
  expect ''   'git checkout task-1234'
  expect ''   'op run --env-file=.env -- npm test'
  expect ''   'op item get Foo --format json'
  expect ''   'op inject -i tpl -o out.conf'
  expect ''   'op inject --in-file tpl --out-file=out.conf'
  expect ''   'git clone git@github.com:me/repo.git'
  expect ''   'curl https://example.com/a:b@c'
  expect ''   'rg "op read" CLAUDE.md'
  expect ''   'nop read'
  ((fail)) && exit 1
  echo ok; exit 0
fi

cmd=$(jq -r '.tool_input.command // empty')
result=$(check "$cmd") || true
[[ -z $result ]] && exit 0
jq -n --arg d "${result%%$'\t'*}" --arg r "${result#*$'\t'}" \
  '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:$d,permissionDecisionReason:$r}}'
