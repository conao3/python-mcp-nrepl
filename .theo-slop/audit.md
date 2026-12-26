# Stage 1 audit

Full review of all 492 lines in the two source modules and tests/test_nrepl.py at 9b2b7bfdd94c79b985ffac5fedb1c9b2f0490320. Three findings await independent verification. No deletion recommended.

## Noncanonical bencode integers pass validation

`src/mcp_nrepl/transport.py:43-54,65-66` (protocol bug)

Both d1:ai-0ee and d1:ai03ee decode successfully, yielding a = 0 and a = 3. The integer parser checks digit count and converts with int(), losing the original spelling. Bencode forbids negative zero and leading zeros in integers. The README promises tool errors for malformed responses.

Call _Decoder(io.BytesIO(data), len(data)).frame() for each ASCII byte string. Require ProtocolError for both while preserving i0e and i-42e.

## An extra space masks acceptance of a missing integer

`tests/test_nrepl.py:62-76` (test precision)

In d1:ai-e e the space after the integer terminator is also an invalid dictionary key. If the parser accepts an empty magnitude as zero, this subtest can still pass on the later ProtocolError.

Use d1:ai-ee and match Missing bencode number to isolate the intended rejection. Keep the other malformed cases.

## Seven peer handlers repeat the same request check

`tests/test_nrepl.py:109,120,131,139,152,209,229` (duplicated logic)

Each reads len(REQUEST) bytes and asserts equality with REQUEST before sending a distinct reply.

Consider sharing the receive and assertion step only. Preserve each response, closure assertion and the separate namespace request at line 95.

## Retained coverage and code

- All 14 tests have observable failure conditions. No test deletion is indicated.
- main serves the installed script and module entry points. The peer, receive and async helpers manage distinct execution boundaries. No redundant wrapper or dead legacy path identified.
- Source comments explain resolver behavior, IDNA exceptions and receive deadlines. No comment merely restates code.
- The 30 ms sleep at tests/test_nrepl.py:158 paces continuing output inside the 250 ms timeout test. Retain it. No avoidable fixed waits identified.
