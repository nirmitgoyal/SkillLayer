# Edge Cases

| Case | Expected behavior |
| --- | --- |
| Undelivered order inside refund window | eligible |
| Confirmed duplicate payment | eligible |
| Missing item with incomplete order evidence | needs_escalation |
| Restaurant-cancelled order | eligible |
| Policy and support-thread conflict | needs_source |
