# Design

## Context

The first texts for users are the messages of `add-resource-graph`. Screens,
notifications and LLM answers follow later and may be written in another programming language. On the
development machine Python writes cp1252 by default, which cannot show Chinese.

## Goals / Non-Goals

**Goals:**
- One set of translation files for the command line now and screens later.
- A missing or wrong translation is found by a test, not by a user.

**Non-Goals:**
- Screens, notifications, reports and LLM answers; their own changes cover them.
- Right-to-left languages and automatic translation.

## Decisions

### JSON files in the i18next style
Each language has one file, `aco/locales/en.json` and `aco/locales/zh-CN.json`, with nested keys,
`{{name}}` placeholders and plural endings such as `_one` and `_other`.

```json
{
  "_meta": {"name": "English", "plural": "one_other", "date": "{{day}} {{month}} {{year}}",
            "months": ["Jan", "Feb", "..."], "decimal": ".", "group": ","},
  "load": {
    "done_one": "{{count}} resource loaded",
    "done_other": "{{count}} resources loaded",
    "unknown_target": "Relation {{relation}} points to {{target}}, which does not exist."
  }
}
```

gettext is in Python's standard library but was rejected: it needs a compile step, and screens would
need another tool to read its files. Babel was rejected because it is a new dependency.

### The language file states its plural rule and formats
`plural` names one of a few built-in rules: `none` (Chinese, Japanese, Korean), `one_other` (English,
German, Spanish) and `zero_one_other` (French, where 0 is singular). A further language with one of
these rules needs only a file. A language with another rule, such as Russian, needs a new rule in the
code first; a file that names an unknown rule is refused on start.

### Code passes keys and values, never text
Functions return or raise a key with its values, for example `("load.unknown_target", {...})`. Only the
outermost layer, now the command line, turns them into text. The database, history and later the
action record store keys and values, so old entries can be read in either language.

### Choice of language
The first of these that is offered is used:

1. `--lang` on the command line
2. the choice saved with `aco lang zh-CN`
3. the environment variables `LC_ALL`, `LC_MESSAGES` and `LANG`
4. the display language of Windows
5. English

Any form of Chinese, such as `zh`, `zh-Hans` or `zh-TW`, selects `zh-CN`, because a reader of
traditional Chinese is better served by it than by English. The choice is saved in the settings file of
the operating system user until ACO has its own accounts.

### UTF-8 everywhere
Files are read and written as UTF-8, and the command line sets its output to UTF-8 on start.

### Content in two languages
Names and descriptions in catalogue files are either plain text, used for all languages, or an object
such as `{"zh-CN": "...", "en": "..."}`. Plain text suits names that are the same everywhere, such as
`CV-T3-012`. An object without the chosen language shows the other one with a mark.

### Output for programs is not translated
`--json` gives keys, identifiers, UTC times and plain numbers in every language.

## Risks / Trade-offs

- [Texts are written directly in code by mistake] → A test runs every command in an artificial language
  whose texts are all marked, and fails when unmarked text appears.
- [A translation is correct in form but wrong in meaning] → A person who reads both languages reviews
  each new text; tests cannot do this.
- [The reader is our own code] → It covers only the rules above, and the files stay usable by i18next.
