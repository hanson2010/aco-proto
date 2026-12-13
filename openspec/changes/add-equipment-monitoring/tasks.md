# Tasks

## 1. Measuring points

- [x] 1.1 Add the area `collection` to the architecture test and `docs/architecture.md`; verify a wrong import fails the test
- [x] 1.2 Read and check tables; verify each refusal names file and point
- [x] 1.3 Add `load-points` and `points`; verify the previous tables stay in use after a refusal, and a viewer may not load
- [x] 1.4 Convert raw values with form, scale and valid range; verify 152 gives 15.2 A and 3276.7 °C gives bad quality without an alert

## 2. Protocols

- [x] 2.1 Add the Modbus TCP reader; verify the examples of the published standard, error answers, broken and late answers
- [x] 2.2 Add the BACnet/IP reader; verify the same cases
- [x] 2.3 Refuse and record everything but reading; verify no write reaches the simulated equipment
- [x] 2.4 Refuse network addresses other than this computer; verify the message names the table

## 3. Collection point

- [x] 3.1 Add the buffer in its own file; verify readings survive a restart and the oldest are dropped after 72 hours
- [x] 3.2 Deliver after a lost connection; verify 2 hours arrive once each, with original times, marked as late
- [x] 3.3 Keep late readings out of alerts; verify a late abnormal reading shows in `evidence` and sends no message
- [x] 3.4 Show a gap of more than 72 hours; verify it counts as missing data
- [x] 3.5 Add the collection point and its relations to the sample airport; verify one alert for a silent point and one for a silent controller

## 4. Simulated equipment

- [x] 4.1 Add conveyor metrics, usual values that follow the load, and point tables to the generator; verify earlier scenarios are unchanged
- [x] 4.2 Answer questions from the simulated values inside a run; verify the same seed gives the same readings
- [x] 4.3 Add `equipment` and `collect`; verify the equipment goes on when `collect` is ended and collecting resumes afterwards
- [x] 4.4 Add `step_s` and create earlier values once; verify a run that stops and goes on gives the same result
- [x] 4.5 Add the five scenarios; verify each faulty field is refused with the name of its file

## 5. Condition and trend

- [x] 5.1 Learn normal values over the load; verify they are stored, stay fixed and exclude standstill
- [x] 5.2 Use them for alerts of `wear` metrics; verify more load raises no alert and IT ranges are unchanged
- [x] 5.3 Add the decline alert; verify it names all related metrics and cases in design.md give the results of the trial
- [x] 5.4 Join later alerts of the same resource to the open incident; verify one incident for wear and unchanged IT incidents
- [x] 5.5 Add `condition`; verify value, parts and each reason for "unknown" in both languages
- [x] 5.6 Add the time left; verify the range against the true time for steady and for faster wear, and the reason when none is shown
- [x] 5.7 Add `finish --replaced`; verify a new start, kept earlier values and the end of the decline alert

## 6. Whole chain

- [x] 6.1 Run all equipment scenarios with 20 seeds each; verify the expected results in design.md
- [x] 6.2 Add escalators read over BACnet/IP by files only, in a test; verify readings, alert and condition without a change to the code
- [x] 6.3 Run all IT scenarios again; verify their results are unchanged
- [x] 6.4 Upgrade a database of the previous version; verify all records are kept
- [x] 6.5 Measure time and size of a simulated week; verify they are stated in design.md
- [x] 6.6 Update the README; verify each command in it runs as written
