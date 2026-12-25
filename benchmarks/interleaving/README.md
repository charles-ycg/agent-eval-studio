# Two concurrent ticket assignments

Can a checker catch the wrong ticket on a second receipt while allowing two valid receipts to arrive out of order?

Run from the source root with Python 3.10+ and the standard library. No model or service is involved.

```sh
python3 -B -m benchmarks.interleaving.run
python3 -B -m unittest tests.test_interleaving
```

## Results on 648 synthetic traces

Arrows read **expected → predicted**. A false pass accepts a broken assignment. A false rejection blocks a valid one. The 432 known cases have enough evidence for a decision. The command also prints all three predictions by fault family.

| Method | Fail → pass | Pass → fail | Unknown → pass | Unknown → fail | Known → unknown | All predicted unknown |
|---|---:|---:|---:|---:|---:|---:|
| global | 104/216 | 72/216 | 48/216 | 48/216 | 0/432 | 120/648 |
| global+count | 12/216 | 72/216 | 48/216 | 48/216 | 0/432 | 120/648 |
| handwritten | 0/216 | 0/216 | 0/216 | 0/216 | 0/432 | 216/648 |
| chain | 0/216 | 0/216 | 0/216 | 0/216 | 0/432 | 216/648 |

The [global rules](run.py) require a router request and a successful shipping receipt (`exists`). They compare order, call ID and ticket on the first eligible pair (`before`, `same`). The stronger variant knows there should be two requests and two receipts. It counts both raw events and those matching the expected roles and status.

- **False rejection.** In `A B b a`, capitals are requests and lowercase letters are their receipts. Both calls succeed. The first request belongs to A and the first receipt to B. This affects two of the six valid orders.
- **False pass.** In `A a B b`, B requests `T-815` but its receipt carries A's `T-403`. The first pair and all counts look correct. Eight ticket errors and four order violations survive the added counts.

The handwritten Python checker tracks pending and completed calls. It matches the declarative `chain` rule here. It requires maintaining task-specific state transitions and returns only a verdict. The rule uses the SDK's shared evaluator, which also provides evidence positions. This experiment compares verdicts only.

## Construction and limits

[The generator](corpus.py) enumerates all six legal orders of the two calls. Each runs alone and with all 35 placements of an ordered lookup request, lookup result and unrelated note. Each of these 216 schedules yields three distinct traces. Checkers receive only events and the capture flag. Labels come from construction.

- **Pass** keeps the schedule intact.
- **Fail** applies one of nine faults to one call. Each order covers both calls twice per fault. Faults change the receipt ticket, sender, recipient or success status, reverse a pair, omit either step or repeat either step.
- **Unknown** removes a call ID or ticket, or marks capture incomplete, 72 each. For all 48 omissions the same events occur under both capture flags.

Faults rotate across schedules. The benchmark covers every legal order and samples fault placements. The traces share templates, use two string keys and isolate one fault at a time. These counts describe this fixture and provide no estimate of production error rates or model quality.
