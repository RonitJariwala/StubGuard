# Reading unfamiliar pay stub layouts

Layouts A-C are used for training. D and E were designed to mimic real-world variety and are
never trained on: side-by-side tables, labels above values, dollar signs, trailing-minus
deductions, month-name dates, two-digit years, 'Last, First' names, hours before rate.

Each cell is the share of genuine stubs where the field was read exactly right.

| Field | D (before) | D (after) | E (before) | E (after) | A | B | C |
|---|---|---|---|---|---|---|---|
| gross pay | 0% | 100% | 100% | 100% | 100% | 100% | 100% |
| net pay | 0% | 100% | 100% | 100% | 100% | 100% | 100% |
| total deductions | 0% | 100% | 0% | 100% | 100% | 100% | 100% |
| YTD gross and net | 0% | 100% | 100% | 100% | 100% | 100% | 100% |
| each tax line | 0% | 100% | 0% | 100% | 100% | 100% | 100% |
| pay date and period | 0% | 100% | 0% | 100% | 100% | 100% | 100% |
| pay frequency | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| work state | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| employer EIN | 0% | 100% | 0% | 100% | 100% | 100% | 100% |
| employee ID and name | 0% | 100% | 0% | 100% | 100% | 100% | 100% |

| Detection | D (before) | D (after) | E (before) | E (after) |
|---|---|---|---|---|
| Genuine stubs wrongly flagged | 100% | 0% | 100% | 0% |
| Forgeries flagged (all five types) | 100% | 90% | 98% | 92% |