# Contributing to Kasblik

Thanks for helping. Kasblik is tested with only a few banks, so the most useful thing you can
do is tell us how it works with yours.

## Your privacy comes first

Kasblik handles bank data, so issues and pull requests never contain real financial data:
no amounts, account numbers, names, transaction descriptions or screenshots of your own
dashboard. What to share instead:

- **Payment types:** `kasblik bank-codes` prints the payment types your banks send, with
  counts, but without amounts, names or account numbers. Read it before you post it.
- **CSV formats:** only the first line of the file (the column names), never the rows.
- **Screenshots:** take them of the demo household, not your own data:
  `demo/make-demo-data`, then `KASBLIK_HOME=demo/home ./kasblik dashboard 8771`.
- **Error messages:** check them for account numbers or names before pasting.

Found a security problem? Don't open an issue; see [SECURITY.md](SECURITY.md).

## Ways to help

- **Report your bank.** Use the "My bank or country" issue form. Tell us what goes wrong
  (card payments seen as subscriptions, transfers between your own accounts counted as
  spending, a CSV that isn't recognised) and paste the `kasblik bank-codes` output.
- **Add a CSV format** for your bank's history or credit card download: one file in
  `src/kasblik/importers/`, see "Adding a bank's CSV format" in the README.
- **Add an investment platform.** Only Trading 212 is supported so far (code in
  `src/kasblik/investments/`). Open an issue first: the rest of Kasblik still assumes that one
  platform in places, so a second one needs a small redesign that's best agreed up front.
- **Teach Kasblik your bank's payment types:** codes and wording live in
  `src/kasblik/payment_kinds.py`, other bank quirks in `src/kasblik/banks.py`.
- **Fix a bug or improve something.** For anything bigger than a small fix, open an issue
  first so we can agree on the approach.

## Development setup

You need Python 3.11 or newer, and Node 22 or newer for the dashboard tests. Working with a
coding agent? It reads [AGENTS.md](AGENTS.md), which has the same rules in short.

```sh
git clone https://github.com/NealimeKenna/kasblik.git
cd kasblik
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
node --test "tests/*.test.mjs"
```

The tests use the demo household and small made-up cases in a temporary folder; they never
touch your own data. GitHub Actions runs them on Linux, macOS and Windows for every push and
pull request.

## How the code is written

- **Python standard library first.** Kasblik needs only `requests` and `pyjwt`. Add a
  dependency only when the standard library really can't do it.
- **The dashboard has no build step:** plain HTML, CSS and JavaScript web components, with
  Chart.js vendored. No frameworks, no npm packages.
- **Names say what things are.** Write words out: `response`, not `r`; `config`, not `cfg`;
  no single-letter names, also not in loops. New functions follow the naming of their
  neighbours.
- **No code comments.** Put the reason in a well-named function or variable; a "why" that
  really matters goes in the commit message.
- **Keep logic inline** unless it's used in more than one place or a function gets hard to
  read top to bottom. Remove code that nothing uses.
- **Bug fixes come with a test** that fails before the fix and passes after it.
- **Texts stay generic.** No bank-specific or country-specific wording outside the bank,
  importer and region modules; the region's locale and currency handle formatting.

## Pull requests

- One change per pull request, with a description of what it does and why.
- Tests pass, and new behaviour has tests.
- Update the README when behaviour or setup changes.
- Commit messages start with a short summary in the imperative ("Recognise card payments
  from Bank X"), followed by the why when it isn't obvious.

## License

Kasblik is licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE): free for
personal and other noncommercial use, not for making money with it. By contributing, you
agree that your contribution is licensed under the same terms.
