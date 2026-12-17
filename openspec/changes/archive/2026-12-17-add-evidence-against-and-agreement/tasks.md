# Tasks

## 1. Analysis

- [x] 1.1 Add evidence against to each candidate in `causes.py` from records it already reads; verify every item refers to a stored record and that scores are unchanged
- [x] 1.2 Keep the resources ruled out in `_possible` with their readings, only when readings are present, good and normal; verify a resource with missing readings is never ruled out
- [x] 1.3 Run the scenarios; verify every expected result is unchanged

## 2. Agreement

- [x] 2.1 Add the agreement column with a database upgrade and store it in `confirm_cause`; verify first, other and outside, and that a later analysis leaves it unchanged
- [x] 2.2 Show for similar past incidents whether their cause was confirmed against or in agreement with the ranking, or not confirmed; verify with the configuration fault run twice
- [x] 2.3 Add the agreement figure with its settings; verify the warning, the list of incidents and "not available"

## 3. Showing it

- [x] 3.1 Show evidence against and ruled-out resources on the incident page and in `aco incident`, in both languages; verify in a browser
- [x] 3.2 Show the agreement figure with the other operating figures; verify in a browser
- [x] 3.3 Run the quick tests
