# Security

Kasblik keeps bank data, bank access and API keys on your own computer, so security problems
matter even though it never runs on a server.

## Reporting a problem

Please report security problems privately, not in a public issue: use **Report a
vulnerability** on the repository's Security tab. Describe what you found and how to
reproduce it, using the demo household (`demo/make-demo-data`) rather than your own data.
You'll get a reply as soon as possible; this is a spare-time project, so please allow a few
days.

## What Kasblik does to protect your data

- The dashboard only listens on 127.0.0.1, only answers requests addressed to `localhost` or
  `127.0.0.1` on its own port (against DNS rebinding), refuses POST requests from other
  websites, and can't be shown inside another site's frame.
- Config, keys and data live in `~/.config/kasblik` and `~/.local/share/kasblik`, created
  readable by you only. Keys are never sent to the browser.
- Bank texts are always shown as plain text, never as HTML.
- Bank access goes through Enable Banking, a licensed account information service, with
  your own application and only your own accounts.

## Supported versions

Only the latest version gets fixes.
