# localisation Specification

## Purpose

Lets every person use ACO in Chinese or English with the same content, and lets further languages be
added without changing code.

## Requirements

### Requirement: Chinese and English
The system SHALL offer all texts it shows or sends in simplified Chinese (zh-CN) and English (en).

#### Scenario: Same result in both languages
- **WHEN** the same query is run once in Chinese and once in English
- **THEN** both show the same resources and figures, each with texts in the chosen language

#### Scenario: Error message
- **WHEN** a load is refused while Chinese is chosen
- **THEN** the reason is shown in Chinese with the identifier of the faulty entry unchanged

### Requirement: Choice of language
The system SHALL let each user choose a language, remember the choice, and otherwise use the
language that the user's browser or terminal asks for, or English if it is not offered.

#### Scenario: Remembered choice
- **WHEN** a person chooses Chinese and runs a later command without naming a language
- **THEN** the result is in Chinese

#### Scenario: Language not offered
- **WHEN** a new user's browser or terminal asks for French
- **THEN** English is shown

### Requirement: Texts in translation files
The system SHALL take every text for users from translation files by a fixed key, so that a further
language needs only a new file.

#### Scenario: Further language
- **WHEN** a complete translation file for another language is added
- **THEN** users can choose that language without a change to the code

#### Scenario: Missing translation
- **WHEN** a text has no translation in the chosen language
- **THEN** the English text is shown and the missing key is recorded

#### Scenario: Incomplete file found by tests
- **WHEN** the Chinese and English files do not contain the same keys and placeholders
- **THEN** the automatic tests fail and name the differences

### Requirement: Whole messages
The system SHALL translate whole messages with named placeholders and plural forms, and not join
them from separately translated parts.

#### Scenario: One and several alerts
- **WHEN** an incident has 1 alert and another has 12
- **THEN** the English text says "1 alert" and "12 alerts", and the Chinese text is correct for both

### Requirement: Formats by language
The system SHALL show dates, times and numbers in the form of the chosen language, and keep stored
values, units and identifiers the same for all languages.

#### Scenario: Date
- **WHEN** 12 December 2026 is shown
- **THEN** it reads "2026年12月12日" in Chinese and "12 Dec 2026" in English

### Requirement: Catalogue content in two languages
The system SHALL let content that people maintain, such as the names of resource types and
resources, have its texts in both languages, and show the other language when one is missing.

#### Scenario: Only Chinese available
- **WHEN** a resource type has only a Chinese name and the user reads English
- **THEN** the Chinese name is shown and marked as not translated
