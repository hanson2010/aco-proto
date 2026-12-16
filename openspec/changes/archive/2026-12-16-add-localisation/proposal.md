# Proposal

## Why

ACO is used in Chinese and English. Adding a second language after texts are spread through the code
is slow and error-prone, so the convention has to exist before the first screen or message.

## What Changes

- Offer every text for users in Chinese and English, starting with the command line. Later changes
  use the same files for screens, notifications and reports.
- Keep all texts in translation files, following the usual i18n convention.
- Let content that people maintain, such as names of resources, have both languages.

## Capabilities

### New Capabilities
- `localisation`: languages, translation files, formats and content in two languages

### Modified Capabilities

None.

## Impact

- **Depends on:** nothing. It comes before or together with `add-resource-graph`, whose messages
  already need it.
- **Reuse:** the file format follows i18next, a common convention for web applications, so that later
  screens can read the same files. The i18next library itself is not used.
- **Dependencies:** none.
