# Roadmap

These are proposals for discussion. See the [changelog](CHANGELOG.md) for implemented changes. Use the [feature proposal](.github/ISSUE_TEMPLATE/feature_request.md) to suggest a different priority.

| Proposed work | How to verify it |
| --- | --- |
| Extend the [parallel pickup tests](tests/test_handoff.py) to a fault in the **last** receipt | Keep the first receipt correct. Show that a wrong return ID fails with evidence and a missing ID remains unknown. See the [first contribution](CONTRIBUTING.md#first-contribution) |
| Add a three-way fan-out fixture to the [interleaving experiment](benchmarks/interleaving/README.md) | Exercise all six arrival orders after the three requests. Keep valid orders passing, then cross a pair and record the first mismatched request and receipt |
| Document an offline adapter for a new event source | Include a synthetic raw trace and a replayable conversion. Verify call IDs, an incomplete capture and one end-to-end verdict without network access |

A useful proposal identifies a decision that the current evidence cannot support. Include the smallest trace that shows the gap and the expected outcome.

中文指引：以上是待讨论的方向。先核对是否已有相同工作，再选一个能离线验证的小改动。已完成的能力见更新记录。
