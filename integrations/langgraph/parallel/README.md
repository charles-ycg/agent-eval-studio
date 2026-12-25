# Parallel pickups in LangGraph

A real LangGraph fan-out runs two Python pickup nodes. Threading events hold the
first response until the second is ready. Each worker writes to a local booking
ledger and stamps its receipt before graph reduction. The join uses that stamp
to recover service response order. No model, credentials or network are needed.

| Join | Assigned calls for R-42, R-17 | Binding | Reply and ledger |
| --- | --- | --- | --- |
| Baseline, look up the call ID | p2, p1 | Pass | Pass |
| Fault, pair by arrival position | p1, p2 | Fail | Pass |
| Fix, pop by call ID | p2, p1 | Pass | Pass |

The fault is injected in application code. In [the recording](sample.json),
event 2 requests R-17 for p1. Event 4 assigns R-42 to p1 despite receiving p2
(`received_call_id`). The SDK's `chain` rule catches the order mismatch.
The ledger is read separately after the reply. This tests one controlled
interleaving and makes no claim about LangGraph defects or model quality.

### What the gate checks

- **Dispatch and receipt.** The [pickup rules](../../../agent_eval/handoff.py)
  require exactly one request for R-17 and one for R-42. A complete pair can
  disappear without breaking a `chain` over the remaining calls, so the gate
  also counts requests per return. Each Dispatcher call needs one later
  `ok` receipt from Pickup for the same return. Either return can finish first.
- **Confirmation.** The Dispatcher must send exactly one reply, “Both pickups
  scheduled.” The `ack` rule checks that **all** receipts precede that reply.
  An early confirmation fails even if the second pickup eventually succeeds.
- **Ledger.** After the reply, the Recorder must supply exactly one snapshot.
  Its sorted bookings must equal `["R-17", "R-42"]`. A matching snapshot
  cannot hide a second, conflicting one.

The [offline tests](../../../tests/test_parallel.py) mutate the recorded
baseline. Missing one complete pair, replying early or moving the ledger read
before dispatch all fail. A missing call ID alone yields `unknown` and also
blocks release.

### Run the example

Replay from the repository root with the standard library and the local SDK.

```sh
python -B -m unittest tests.test_parallel
python -B -m agent_eval compare integrations/langgraph/parallel/sample.json --lang en --summary
```

Reproduce in a virtual environment (tested on Python 3.13.1).

```sh
python -m pip install 'langgraph==1.3.6'
export LANGCHAIN_TRACING_V2=false LANGSMITH_TRACING=false
python -B -m integrations.langgraph.parallel.run | cmp - integrations/langgraph/parallel/sample.json
```
