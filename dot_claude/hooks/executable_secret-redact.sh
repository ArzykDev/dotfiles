#!/usr/bin/env bash
# Keeps secrets out of the model context. Two modes, picked by hook event:
#   PostToolUse: scans every string in tool_response with betterleaks and
#     swaps each secret for a placeholder via updatedToolOutput.
#   PreToolUse: denies Edit/Write/Bash input that contains a placeholder, so
#     a redacted read can't be written back over the real secret.
# A tripwire, not a sandbox: only what betterleaks' rules catch is redacted,
# and the transcript/telemetry may still hold the original tool output.
#
# Self-test: secret-redact.sh --test
set -euo pipefail

# Homebrew first: a project's mise pin can put betterleaks 1.x on PATH, whose
# flags and JSON differ from the v2 ones used here.
PATH="/opt/homebrew/bin:/home/linuxbrew/.linuxbrew/bin:$PATH"

# Split so this file never contains the marker itself.
MARK="[REDACTED""-SECRET:"

redact() {
  local in=$1 strings findings
  command -v betterleaks >/dev/null ||
    { echo "secret-redact: betterleaks not on PATH, output NOT scanned" >&2; return 0; }
  strings=$(jq -r '[.tool_response | .. | strings] | join("\n")' <<<"$in")
  [[ -z $strings ]] && return 0
  findings=$(betterleaks stdin --no-banner -l error --exit-code 0 \
    -o - <<<"$strings" 2>/dev/null) ||
    { echo "secret-redact: betterleaks failed, output NOT scanned" >&2; return 0; }
  # Longest first so a secret nested in another rule's match is fully covered.
  findings=$(jq -c '[.findings[] | select(.match.value | length >= 8) | {s: .match.value, r: .rule_id}]
    | unique_by(.s) | sort_by(-(.s | length))' <<<"$findings")
  [[ $findings == "[]" ]] && return 0
  jq -c --argjson f "$findings" --arg m "$MARK" '
    (.tool_response | walk(if type == "string"
      then reduce $f[] as $x (.; split($x.s) | join($m + $x.r + "]")) else . end)) as $out
    | {hookSpecificOutput: {hookEventName: "PostToolUse", updatedToolOutput: $out,
        additionalContext: ("Secrets in this output were replaced with " + $m + "<rule>] placeholders. Never write a placeholder back to a file; edit around it or ask the user.")}}' <<<"$in"
}

guard() {
  jq -c --arg m "$MARK" '
    select([.tool_input | .. | strings] | any(contains($m)))
    | {hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny",
        permissionDecisionReason: ("Input contains a " + $m + "...] placeholder, which would overwrite a real secret. Edit around the redacted span or ask the user.")}}'
}

if [[ ${1:-} == --test ]]; then
  fail=0
  tok="ghp_$(printf 'a1B2c3D4e5%.0s' 1 2 3 4)"
  in=$(jq -nc --arg t "$tok" '{hook_event_name:"PostToolUse",tool_name:"Read",
    tool_response:{type:"text",file:{filePath:"/x",content:("a\nGITHUB_TOKEN=" + $t + "\nb"),numLines:3}}}')
  out=$(redact "$in")
  grep -q "$tok" <<<"$out" && { echo "FAIL: token survived"; fail=1; }
  [[ $(jq -r '.hookSpecificOutput.updatedToolOutput.file.numLines' <<<"$out") == 3 ]] ||
    { echo "FAIL: shape not kept: $out"; fail=1; }
  [[ -z $(redact '{"tool_response":{"stdout":"hello world","stderr":""}}') ]] ||
    { echo "FAIL: clean output touched"; fail=1; }
  [[ $(jq -nc --arg m "${MARK}x]" '{tool_input:{content:("k=" + $m)}}' | guard |
    jq -r .hookSpecificOutput.permissionDecision) == deny ]] || { echo "FAIL: guard"; fail=1; }
  [[ -z $(guard <<<'{"tool_input":{"content":"fine"}}') ]] || { echo "FAIL: guard false positive"; fail=1; }
  ((fail)) && exit 1
  echo ok; exit 0
fi

in=$(cat)
case $(jq -r '.hook_event_name' <<<"$in") in
  PostToolUse) redact "$in" ;;
  PreToolUse) guard <<<"$in" ;;
esac
