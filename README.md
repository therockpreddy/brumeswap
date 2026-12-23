# Brumeswap

A trade finder for [Myths of Brume](https://mythsofbrume.com), a two-player trading card game whose cards live on the Solana blockchain.

**Try it: https://therockpreddy.github.io/brumeswap/**

Enter a wallet address to see which players hold cards you need and could use your spares. Pick the cards for each side, then copy the offer and send it to them. You can also see all your cards, or every card your collection is missing, and copy the list, or look up cards by name, rules text, prisma or type. Each card has its own page showing everyone who holds it, who may be able to spare it and what they may want back, with a link you can share, such as `#card=MOB-181`.

**Swap offers** lists the open offers on the game's own swap board, and with your wallet entered, shows which ones you have the cards for. Each one links to the game, where you accept it.

Brumeswap only reads public data. It never connects to a wallet, and it can't move cards.

## How it works

There is no server. A scheduled job reads the blockchain, saves one data file and publishes the site. All the matching happens in the visitor's browser.

```
Solana → update.py → docs/data.json → GitHub Pages → docs/match.js in the browser
```

| File | What it does |
|---|---|
| `update.py` | Reads every revealed card and its owner, and writes `docs/data.json`. Counts packs and writes `docs/packs.json`, and packs and PX by wallet in `docs/players.json`. Uses only the Python standard library |
| `docs/swaps.json` | Open offers on the game's swap board, rewritten at each refresh |
| `docs/match.js` | The matching rules, with no page code, so you can reuse them elsewhere |
| `docs/index.html` | The page: layout, styles and interface |
| `docs/stats.html` | Pack stats: the latest packs opened and the cards inside, packs minted and opened by hour, how many of each pack are minted, opened and left, and packs and PX by wallet |
| `docs/cards.json` | The 300 cards: ID, name, prisma (as `color`), type, print run, cost, attack, defense, block and rules text. Prisma symbols are written out as words |
| `docs/names.json` | Names to show beside a wallet address, taken from the game's leaderboard on 15 December 2026, or the main `.sol` name its owner chose, as of 16 December. Players can change their names, so the address is always shown too. `pool` marks an address that isn't a player, such as the Suns Swap wallets. It is listed, but never counted as able to buy a pack. To add, fix or remove one, open an issue or edit this file. `"market": true` marks a marketplace's holding account, whose cards are shown as for sale and left out of trades |
| `docs/cards.webp` | Card pictures in one image, 20 across and 15 down, 140×196 pixels each, in the same order as `cards.json`. Saved without loss, because the download buttons cut their pictures from it |
| `docs/suns.webp` | The art hidden behind the symbol on the 15 Suns, 140×27 pixels each, stacked in card order. Used for “Download art” |
| `docs/decks.json` | The five free daily decks, in the order the game rotates them, as of 20 December 2026. `cards` works like it does in `data.json` |
| `match.test.js` | Tests for the matching rules, including a run against the current data |
| `.github/workflows/site.yml` | Refreshes the data about every 5 minutes, runs the tests and publishes the site |

`data.json` looks like this. The numbers inside `cards` are positions in `cards.json`, counting from 0, followed by how many copies the wallet holds. `hidden` counts cards that are still face down.

```json
{ "generated": "2026-12-16T13:00:00Z", "wallets": { "<address>": { "hidden": 0, "cards": { "5": 2, "87": 1 } } } }
```

`listed` holds cards that are for sale: position in `cards.json` (`null` if face down), the card's address, the marketplace, and the price in SOL and seller when they can be read. Magic Eden prices come from its free public feed, and Tensor prices from Tensor's accounts on the blockchain. Neither needs a marketplace key.

`swaps.json` comes from the swap program on Solana (`SWAPS` in `update.py`), not from the game's website. Each offer has its address (`id`), who made it (`by`), when it ends (`until`, Unix time), the cards offered (`give`; `any` means the taker picks one) and the cards asked for. `want` has a list for each card asked for, and any card on that list will do. Offers that have ended, or whose cards have moved, are left out. `offers` is `null` if they couldn't be read.

`players.json` has, for each wallet, packs `bought` and `opened`, PX `spent` on packs, and `px` left in the wallet (`oldPx` is the legacy PX token, which has to be upgraded 1:1 before it can buy packs). `unclaimed` is PX earned by the Critters Cult, Suns Saga and Solsunsets NFTs the wallet holds now, refreshed about once an hour (`unclaimedAt`). `gumdrop` is legacy PX the wallet can still claim, from the allocations in `gumdrop.json`. `first` and `last` are when the wallet first and last bought a pack (Unix time). `rips` holds the latest 60 packs opened, by transaction: `time`, `wallet`, pack `type` and its six `cards`, as positions in `cards.json` (or a card's address while it's still face down). It also lists wallets that hold or have earned PX but haven't bought a pack, leaving out trading pools and the game's own wallets. Packs are counted from the pack transactions since launch. `hours` has packs `[bought, opened]` by pack type for each hour (UTC). `byName` marks counts made since pack types began coming from pack names. `seen` marks the last transaction counted, so each refresh only reads newer ones. `python update.py --recount` starts again from launch and takes several minutes.

`packs.json` has the pack counts. `total` is packs minted plus what that pack's candy machine still has to sell. All packs share one collection, so the type comes from the pack's name. Packs the developers minted and burned before launch are left out.

## How trades are suggested

1. **What you need.** In your chosen prisma (the game's word for its five colors): up to 4 copies of each card, enough Suns for a deck (22, split between your prisma), and one of each relic. If you choose "Collect them all", one of every card.
2. **What you can spare.** Cards outside your prisma, and copies beyond 4. For collectors, duplicates.
3. **What others need.** The same rules. A wallet with at least 12 cards is assumed to be building any prisma that makes up a third or more of them. Anyone else is treated as a collector.
4. **Who comes first.** The wallet that allows the biggest even trade.
5. **The suggested offer.** Up to four one-for-one pairs with the same print run, scarcest first. If nothing pairs evenly, it offers the closest single pair and says who it favors.

A card's page lists every holder, grouped by how likely a swap looks. Wallets with fewer than 12 cards are marked "Hard to say".

These are guesses. Brumeswap doesn't know who wants to trade or which cards are strong.

## Run it on your computer

You need Python 3 and, for the tests, Node 22 or newer. There is nothing to install.

```
python -m http.server 8000 -d docs
npm test
```

Then open http://localhost:8000. The saved data is enough to try it. To refresh it, get an API key from [Helius](https://www.helius.dev), put it in the `HELIUS_KEY` environment variable, and run `python update.py`.

## Publish your own copy

1. Fork this repository.
2. In **Settings → Pages**, set **Source** to **GitHub Actions**.
3. In **Settings → Secrets and variables → Actions**, add a secret named `HELIUS_KEY`. Without it, the site still publishes, using the saved data.
4. Open the **Actions** tab, turn workflows on, and run **Refresh and publish**.

Never put the key in a file here. GitHub pauses scheduled jobs in public repositories after 60 days without activity, and you can turn them back on in the **Actions** tab.

## Ideas for taking it further

- Want lists, so players can say what they're after
- A way to mark yourself as open to trades, or to hide your wallet
- Card strength or recent prices, so offers compare more than print runs
- Signing a swap in the browser, so both cards move together or not at all
- Another game: change the collection address in `update.py`, replace `cards.json` and `cards.webp`, and adjust the prisma and deck rules in `match.js`

## License

The code is under the [MIT license](LICENSE), so you can use, change and share it. That doesn't cover the card names, text and art, which belong to the creators of Myths of Brume.

Made by a fan. Not an official Myths of Brume site.
