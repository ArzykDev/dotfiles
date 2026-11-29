#!/usr/bin/env bash
# PreToolUse/Bash guard for the git rules in CLAUDE.md: stage only the task's
# files, confirm destructive operations, no accidental issue-closing keywords.
#
# Self-test: git-guard.sh --test
set -euo pipefail

# shortcut: only `-C <dir>` is recognised between git and the subcommand;
# extend if other global options (-c, --git-dir) start showing up.
G='(^|[^[:alnum:]_-])git[[:space:]]+(-C[[:space:]]+[^[:space:]]+[[:space:]]+)?'

# Prints "deny|ask<TAB>reason" for a bad command, nothing otherwise.
check() {
  local cmd=$1
  if grep -Eq "${G}add[[:space:]]+(.*[[:space:]])?(-A|--all|\.)([[:space:]]|$)|${G}commit[[:space:]]+(.*[[:space:]])?-[[:alpha:]]*a[[:alpha:]]*([[:space:]]|$)" <<<"$cmd"; then
    printf 'deny\t%s' 'Stage only the files this task touched, by path. No git add -A / . / --all or commit -a.'
  elif grep -Eq "${G}(reset[[:space:]].*--hard|clean([[:space:]]|$)|push[[:space:]](.*[[:space:]])?(--force|-[[:alpha:]]*f[[:alpha:]]*([[:space:]]|$)|\+[^[:space:]])|(checkout|restore)[[:space:]]+(--[[:space:]]+)?\.([[:space:]]|$))" <<<"$cmd"; then
    printf 'ask\t%s' 'Destructive git operation (hard reset, clean, force-push or discarding changes). Confirm it is intended.'
  # shortcut: --body-file / -F contents are not inspected.
  elif grep -Eq "${G}commit[[:space:]]|(^|[^[:alnum:]_-])gh[[:space:]]+pr[[:space:]]+(create|edit)" <<<"$cmd" &&
       grep -Eiq '(^|[^[:alnum:]])(close[sd]?|fix(e[sd])?|resolve[sd]?)[[:space:]:]+(([[:alnum:]_.-]+/[[:alnum:]_.-]+)?#[0-9]+|https://github\.com/[^[:space:]]+/issues/[0-9]+)' <<<"$cmd"; then
    printf 'ask\t%s' 'Message contains an issue-closing keyword (e.g. "Fixes #42"); merging will close that issue. Use Ref/Part of instead unless approved.'
  fi
}

if [[ ${1:-} == --test ]]; then
  fail=0
  expect() {
    local want=$1 cmd=$2 got
    got=$(check "$cmd" | cut -f1)
    [[ $got == "$want" ]] || { echo "FAIL: want '${want:-none}' got '${got:-none}': $cmd"; fail=1; }
  }
  expect deny 'git add -A'
  expect deny 'git add .'
  expect deny 'git -C repo add --all && git commit -m x'
  expect deny 'git commit -am "wip"'
  expect deny 'git commit -a -m "wip"'
  expect ask  'git reset --hard HEAD~1'
  expect ask  'git clean -fdx'
  expect ask  'git push --force-with-lease origin main'
  expect ask  'git push -f'
  expect ask  'git push origin +main'
  expect ask  'git checkout -- .'
  expect ask  'git restore .'
  expect ask  'git commit -m "feat: x" -m "Fixes #42"'
  expect ask  'gh pr create --title t --body "Closes owner/repo#7"'
  expect ask  'gh pr edit 3 --body "resolves https://github.com/o/r/issues/9"'
  expect ''   'git add src/a.ts dot_claude/settings.json'
  expect ''   'git add ./foo'
  expect ''   'git commit -m "fix(hooks): handle #12 edge case" --amend'
  expect ''   'git commit -m "feat: x" -m "Ref #42"'
  expect ''   'git push origin main'
  expect ''   'git reset HEAD~1'
  expect ''   'git checkout -- src/a.ts'
  expect ''   'echo "fixes #42" > notes.txt'
  ((fail)) && exit 1
  echo ok; exit 0
fi

cmd=$(jq -r '.tool_input.command // empty')
result=$(check "$cmd") || true
[[ -z $result ]] && exit 0
jq -n --arg d "${result%%$'\t'*}" --arg r "${result#*$'\t'}" \
  '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:$d,permissionDecisionReason:$r}}'
