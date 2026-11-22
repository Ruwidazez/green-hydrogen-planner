---
name: Timestamp arithmetic
description: Pandas datetime precision varies; hourly spacing must be resolution-independent.
---

Compare elapsed timedeltas to an hour rather than comparing `asi8` integer
differences to a nanosecond constant.

**Why:** The installed pandas can infer microsecond precision for ordinary ISO
timestamps. Assuming nanoseconds rejected genuine contiguous hourly NASA data.

**How to apply:** Any elapsed-hour validation should compare timedeltas directly,
or explicitly normalize precision before integer arithmetic.
