# Tasks

## 1. Translation files

- [x] 1.1 Add the reader for translation files with keys, placeholders and the three plural rules; verify tests cover 0, 1 and 12 in each rule, a missing value and an unknown plural rule
- [x] 1.2 Add the fallback to English and the record of missing keys; verify a test removes one Chinese text and finds the English text and the recorded key
- [x] 1.3 Add `en.json` and `zh-CN.json` for the help and language commands; verify a test compares their keys and placeholders and fails for a changed copy
- [x] 1.4 Add dates and numbers by language; verify 12 December 2026 and 1234.5 in both languages

## 2. Choice of language

- [x] 2.1 Add the order of choice and the matching of language names; verify tests cover each of the five steps, `zh-TW` and French
- [x] 2.2 Add `aco lang` and `--lang` with the saved choice; verify a test sets Chinese and reads a later command in Chinese
- [x] 2.3 Set the output to UTF-8; verify a command started with cp1252 as default prints Chinese without an error

## 3. Content and safeguards

- [x] 3.1 Add the choice between languages for catalogue texts; verify tests cover plain text, both languages and one missing language
- [x] 3.2 Add the artificial language test for texts in code; verify it fails for a command with a direct text
- [x] 3.3 Describe the choice of language and how to add a language in the README; verify a test adds a third language by file only
