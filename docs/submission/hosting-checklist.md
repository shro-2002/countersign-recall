# Hosting the console: checklist

Only the folder `dashboard/public/` is published: one page and one file of headers. It has no keys, asks the network for nothing, and cannot approve anything.

## Before

- [x] `uv run python scripts/build_judge_app.py` leaves `git status` clean, so the page belongs to this commit
- [x] `uv run pytest -q tests/test_judge_app.py` passes
- [x] `grep -nE "sk-ant|nvapi-|gsk_|mko_|Bearer |/Users/" dashboard/public/index.html` finds nothing

## Publish

- **Cloudflare Pages or Netlify:** folder `dashboard/public`, no build command. The headers file adds protection against framing.
- **GitHub Pages:** also works. It ignores the headers file, so other sites can put the page in a frame. For a page that only shows recorded results this is acceptable.

## After, in a private window

- [x] The page opens without a sign-in and the first box is *Why did the agent say that?*
- [x] *Start the 2-minute walkthrough* goes through all six steps, *Evidence tour* through its four stops
- [x] *Audit*, *Integrity* verifies the records and catches a changed one
- [x] The developer tools show one request and no error
- [x] It works on a phone
- [x] The address is in the README
- [ ] The address is in the entry form and in the description of the video
