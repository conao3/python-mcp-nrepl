# Stage 2 independent disproof

Reviewed fffa0e9229f3520942a5b448148ab4da49d9c00d. Counts include three audit findings and one encoding candidate.

3 survived / 1 disproved / 0 vetoed

## Survived - Noncanonical bencode integers pass validation

`src/mcp_nrepl/transport.py:43-54,65-66`

A loopback peer sent d1:ai-0ee, d1:ai03ee and d1:ai-03ee separately, each followed by DONE. action_nrepl returned JSON values 0, 3 and -3. The status check therefore does not catch these invalid bencode integers. README.md lines 83-86 promise tool errors for malformed responses. Reject negative zero and leading zeros before int conversion in the signed integer path only. Preserve the shared string length parser, valid i0e and i-42e controls, and ProtocolError to ToolError translation.

## Survived - An extra space masks acceptance of a missing integer

`tests/test_nrepl.py:62-76`

Both d1:ai-e e and d1:ai-ee currently raise Missing bencode number. An in-memory decoder subclass that returned zero only for missing signed magnitudes still raised ProtocolError on the space (invalid dictionary key), satisfying the existing broad assertion. The compact frame instead decoded to a = 0 and exposed the regression. Use the compact frame with a focused Missing bencode number assertion. Keep the other cases.

## Disproved - Seven peer handlers repeat the same request check

`tests/test_nrepl.py:109,120,131,139,152,209,229`

The seven checks are real, but receive already handles partial reads and REQUEST centralizes the bytes. Each assertion checks an independent exchange across evaluation errors, EOF, status, frame limits, timeout, IPv6 and installed stdio. A helper would move one assertion behind another call without eliminating work or fixing a defect. Keep the distinct namespace request at line 95 and closure checks.

## Survived - Single join for large UTF-8 requests

`src/mcp_nrepl/transport.py:17-26 (10wh.md)`

On CPython 3.14.10, A and B from 10wh.md matched byte for byte for empty, nil, mixed Unicode and large quoted code, each with and without ns. Two preliminary 12-pair alternating runs gave medians 1.549x and 1.577x, with third-smallest ratios 1.488x and 1.549x. To resolve the borderline result, a separate 48-pair run alternated AB and BA, starting AB, 20 calls per batch with ns=user. For the quoted 1,048,576 three-byte characters, median A/B was 1.5483x and 39/48 pairs reached 1.5x. The 18th smallest ratio was 1.5355x (one-sided sign bound with 97.03% coverage assuming independent pairs). Shared VM timing can vary. Repeating with nil gave only 1.3987x median. Qualify only the large encoding workload. Preserve sorted keys and UTF-8 byte lengths. evaluate encodes once before its deadline, so no end-to-end gain is established.

## Coverage and safeguards

All 14 unchanged unittest cases passed on CPython 3.14.10 with mcp 2.4.1, including installed stdio. The pin differs from the baseline only in Stage 1 reports. Preserve the console and module entry points, main, app, action_nrepl schema and JSON results, evaluate and ProtocolError. No API removal or test deletion qualifies.

Victim-sleep veto applies at tests/test_nrepl.py:158. Keep the 30 ms pacing for 100 writes against the 250 ms deadline so a peer can continue past timeout. Stage 1 proposed no sleep reduction, so this guard adds no counted finding.

CI runs discovery once. Release validates a build before tagging and rebuilds from the tag for publication. No measured net saving justifies changing provenance. No workflow or lock change.

WORKFLOW_ACTIONS_LOCK_NEEDED: no
