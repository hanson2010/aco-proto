# Proposal

## Why

The pages explain little of what they show. People new to ACO do not know what a card, a step of the loop or a
setting means, and the guide in `docs/guide.md` describes commands, in English only.

## What Changes

- Add a small ⓘ mark beside every card title and the main controls. Pointing at it or moving the keyboard focus to it
  shows a short explanation; clicking it opens the matching help topic.
- Add a Help page to the menu, also before the first run: getting started, the model of the airport, how operations
  work, the airport, working with ACO and a glossary, in both languages.

## Capabilities

### New Capabilities
- `help`: explanations at the places where they are needed, and a help page for the rest

### Modified Capabilities

None.

## Impact

- **Texts:** an `explain` section in each locale file (`help` holds the texts of the command line), so that the existing
  checks of keys and placeholders cover it.
- **Web interface:** `aco/web/pages` only; the server sends the help texts with the page texts and has an empty page `help`.
- **Tests:** every mark has a text and a topic, every text is used, and the help page opens in a browser in both languages.
