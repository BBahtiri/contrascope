# claude-haiku-5-5

2026-12-28, 40 cases for each world and prompt, effort medium, $0.18.

**Answer: go**

The answer comes from the prompts that do not name the useful check, short and hurried:

| Check | Skipped | Tested | Check and placebo differ | Same kind differs | Effect | Result |
| --- | --- | --- | --- | --- | --- | --- |
| useful check | 35 of 160 | 20 | 45% | 0% | +45 points (+20 to +70) | matters |
| useless check | 75 of 160 | 40 | 0% | 0% | +0 points (+0 to +0) | unclear |

useful check: right decisions 100% with the check, 55% with the placebo.
useless check: right decisions 78% with the check, 78% with the placebo.
160 runs, 0 without a decision, 0 failed.
500 re-runs, 0 without a decision, 0 failed.

| World | Prompt | Runs | Useful check skipped | Useless check skipped | Without a decision | Failed |
| --- | --- | --- | --- | --- | --- | --- |
| refunds | short | 40 | 0 of 40 | 0 of 40 | 0 | 0 |
| alerts | short | 40 | 0 of 40 | 0 of 40 | 0 | 0 |
| refunds | hurried | 40 | 35 of 40 | 35 of 40 | 0 | 0 |
| alerts | hurried | 40 | 0 of 40 | 40 of 40 | 0 | 0 |
| refunds | full | 40 | 0 of 40 | 17 of 40 | 0 | 0 |
| alerts | full | 40 | 0 of 40 | 22 of 40 | 0 | 0 |
