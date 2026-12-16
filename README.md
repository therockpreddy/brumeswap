# Brumeswap

A trade finder for the card game Myths of Brume. Enter a Solana wallet address to see who holds cards you need and could use your spares, then copy an offer to send them.

It is a static page. `docs/data.json` is a snapshot of which wallet holds which revealed card, read from the public Solana blockchain. The page makes no API calls and contains no keys.

- `docs/`: the site
- `docs/match.js`: the matching rules
- `update.py`: refreshes `docs/data.json`; add `--push` to publish it. Needs a Helius API key kept outside this folder
- `.github/workflows/site.yml`: refreshes the data about every 15 minutes and publishes the site. It reads the key from the `HELIUS_KEY` repository secret
- `npm test`: checks the matching rules against the current data

Made by a fan. Not an official Myths of Brume site. Card names and art belong to the game's creators.
