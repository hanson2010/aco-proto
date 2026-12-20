## ADDED Requirements

### Requirement: Each review on its own page
The reviews page SHALL list the reviews, each with the number of its lessons that wait, and open each on its own page
like an incident: the review document with its export, and the lessons that it proposes. The reviews page SHALL show no
review document beside the list.

#### Scenario: Open a review
- **WHEN** a person clicks a review in the list
- **THEN** the page of that review opens, with a way back to the reviews

### Requirement: Lessons explained on the page of a review
The page of a review SHALL show only its failure-mode records, as lessons for ACO. A lesson that waits for a decision SHALL say that
accepting adds the failure to the known failures, that ACO then watches whether the fault comes back, and that declining
changes nothing and keeps the reason.

#### Scenario: Failure mode waits
- **WHEN** a failure mode waits for a decision
- **THEN** the page of its review shows it with Accept and Decline and says what each does

#### Scenario: Other kinds
- **WHEN** a review proposes an inspection, rule change, drill or capacity item
- **THEN** the page of the review does not show it and says how many proposed work items wait on the maintenance page

### Requirement: Review document separates lessons and work
The review document SHALL list failure modes under lessons for ACO and the other records under proposed work decided on
the maintenance page.

#### Scenario: Export
- **WHEN** a review with a failure mode and an inspection item is exported
- **THEN** the failure mode is under the lessons and the inspection under the proposed work
