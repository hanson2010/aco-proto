# Tasks

## 1. Readings and simulation

- [x] 1.1 Add the metrics, points and usual values of plant and areas; verify they are read through the points and cannot be written
- [x] 1.2 Simulate areas, plant and weather with their own fast controllers; verify a sudden rise of the temperature is handled without ACO
- [x] 1.3 Add `highest_water_temp_c`; verify a description with a wrong range is refused

## 2. Proposals

- [x] 2.1 Add the model with `catalogue/cooling.json`; verify it against a calculation by hand
- [x] 2.2 Propose the best setting; verify night, normal load, a comfort limit and no useful change
- [x] 2.3 Use the existing approval; verify expiry without a work order, and that a setting outside the range is refused before approval
- [x] 2.4 Make no proposal with old data or an open incident of the plant; verify each case

## 3. Results

- [x] 3.1 Check comfort for 60 minutes; verify the earlier setting is restored when an occupied area leaves its range
- [x] 3.2 Compare the energy with the model; verify a saving smaller than the error is not claimed
- [x] 3.3 Add the command `cooling`; verify both languages

## 4. Worn chiller

- [x] 4.1 Correct the efficiency for weather and water; verify a hot day alone shows no decline
- [x] 4.2 Add `chiller-wear` and `hot-day`; verify one incident with its shares, and none
- [x] 4.3 Describe the failure of the chiller; verify it is named and its source is stated

## 5. Completion

- [x] 5.1 Run the checks named in design.md; verify their results and state them there
- [x] 5.2 Upgrade a database of the previous version; verify its records are kept
- [x] 5.3 Update README, `docs/architecture.md` and `docs/requirements/scenarios.md`; verify each command runs as written
