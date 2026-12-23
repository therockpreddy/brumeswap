"""Refresh docs/data.json, docs/swaps.json, docs/packs.json and docs/players.json from the Solana blockchain. Read-only.

  python update.py          refresh the files
  python update.py --recount   the same, but count every pack bought and opened again from launch
  python update.py --push   refresh, check for secrets, then commit and push only those files

The Helius key comes from HELIUS_KEY, or from the file named in HELIUS_KEY_FILE
(default: ../helius.api.txt). It must stay outside this folder.
"""
import base64, collections, concurrent.futures, datetime, hashlib, json, os, re, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
CARDS = '7bkPr1jBe9hiVfaqqv428RtJ58sH5BprMJxmB22MF4VS'   # the game's card collection
# Every pack is in one collection, so its type comes from its name. Until 19 December 2026 each prisma pack had a
# collection of its own, and the ones opened before then are still listed there.
PACK_GROUPS = [
    'GqQycVz8bqzH1aPBoVDiJGdnv7LMZ4jaxwTZ6joGBPSK',
    '7HqJAG96A4whnmAhtrh6vRn8F9EdQiHZ7XHJNzSnSTah',
    '9ftMfS6uGNq3qB93acNrnUpiV6Y5NKyNdRtpKvbVHiir',
    '59GbbXQRhDNtMByXYosdUAbjgMw2ThCEC8hdEfeJwic1',
    'GQVWB4AaaU1gXAwJrRorWLdLAia1h2uu7zoaqeQ65Mef',
    'Cqc7P9hVorcpnYFgonAsuNa5vvdqndDnBx8vNMgMMBti',
]
# The candy machine selling each pack, and the test packs the developers minted and burned before launch, which aren't counted.
PACKS = {
    'basic': ('HfBbF4iZT948eHnq2wqGwvEzaA52sgTFPa9M722TocYa', 9),
    'foramen': ('DXH8NjSaPqz447a3y5HvYymbFYLMHrTCpcFLWMfnvweQ', 1),
    'fulminis': ('5eFFQdJWHV1Nhz7W5hDDikcGKsZ9zen4Du1tUAq5VWjh', 0),
    'ignis': ('BWns61r6eKxV4urwJEU8HZ6cmz9ktXtq1hJovtX3AdQ7', 1),
    'nexus': ('BpxgYVf4hwNPHv1pNk7Fs15SDyN6LaHoRakHRA2PU2uz', 1),
    'splendor': ('TsrAzCiUY8nf6deDAPx8UHwGpbwyvXgKCsYYPt59b12', 1),
}

# Packs cost 222 PX or 0.2 SOL, paid to the game's treasury. The old PX token can't buy them until it's upgraded 1:1 at sunsstudio.com/upgrade.
PX = 'pxjr2q3edRsATaxgXaNYsFfYdmQwMy3HdL175SR7QY3'
OLD_PX = 'PXLSmSBWHU8yAqNof9Ry2LPsZxHSYB4xXsBaQWUmEzV'
# Critters Cult, Suns Saga and Solsunsets NFTs each earn PX, which stays with the NFT until someone claims it.
# The ledger holds three bytes per NFT, in the order of the site's list: the minute it was last claimed, counted from the start.
EARNERS = 'https://sunsstudio.com/nfts.json'
REWARDS, LEDGER = 'DB6pAQTxBVd8GdmrqeJT3GLLXSMm2gqmALuTwEgW9Zw3', '8An7pFW95BUrJSKwNoz8ycTAXnXPk4SdgqEfZkUZXA7r'
# The treasury and the wallet that issued the old PX, which aren't players
TEAM = {'DEV1e7Rej7bc8tcWhgXQdMLLFAnm7gCnroAmkc7KyVSX', 'EKx4b376L4XkzKY7eTQ2SzXBwH4NKuHHjKbCpckJQyTZ'}
RIPS = 60                  # how many of the latest opened packs to keep, with their cards
LAUNCH = 1797350400        # 15 December 2026, 16:00 UTC; anything earlier is the developers testing

# Marketplace programs that hold each listed card in an account of their own
TENSOR = 'TCMPhJdwDryooaGtiocG1u3xcYbRpiJzb283XfCZsDp'
PROGRAMS = {TENSOR: 'Tensor', 'TAMM6ub33ij1mbetoMyVBLeKY5iP41i4UPUJQGkhfsg': 'Tensor', 'mmm3XBJg5gk8XJxEKBvdgptZz6SgK4tXvn36sodowMc': 'Magic Eden'}
LISTINGS = 'https://api-mainnet.magiceden.dev/v2/collections/myths_of_brume/listings?listingAggMode=true&limit=100&offset='

# The game's own swap board. An offer is an account of this program; the offered cards stay in the maker's wallet
SWAPS = 'HzCL8hK3uhogDCVwJDfddN5h3jhW5DEMMpYzKbVebfAT'
# What an offer can ask for by kind instead of by card, in the order the program numbers them
KINDS = ['Action', 'Entity', 'Glitch', 'Locus', 'Phenomenon', 'Relic', 'Sun']
COLORS = ['foramen', 'fulminis', 'ignis', 'nexus', 'splendor', 'none']
SUBTYPES = ['Cultist', 'Librarian', 'Wanderer', 'Forger', 'Forest', 'Blight', 'Cave', 'Haven', 'Domain', 'Mountain', 'Maze', 'none']


def key():
    k = os.environ.get('HELIUS_KEY')
    if k: return k.strip()
    path = os.environ.get('HELIUS_KEY_FILE') or os.path.join(ROOT, '..', 'helius.api.txt')
    with open(path, encoding='utf-8-sig') as f: return f.read().strip()


def rpc(k, method, params):
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).encode()
    err = ''
    for n in range(5):
        try:
            req = urllib.request.Request('https://mainnet.helius-rpc.com/?api-key=' + k, body, {'Content-Type': 'application/json', 'User-Agent': 'brumeswap'})
            d = json.load(urllib.request.urlopen(req, timeout=60))
            if 'result' in d: return d['result']
            err = str(d.get('error'))
        except Exception as e: err = str(e)
        time.sleep(1 + n)
    sys.exit(f'{method} failed: ' + err.replace(k, '<key>'))


def group(k, collection):
    page = 1
    while True:
        items = rpc(k, 'getAssetsByGroup', {'groupKey': 'collection', 'groupValue': collection, 'page': page, 'limit': 1000})['items']
        yield from items
        if len(items) < 1000: return
        page += 1


def left(k):
    """Packs each candy machine still has to sell, by pack type."""
    found = rpc(k, 'getMultipleAccounts', [[machine for machine, _ in PACKS.values()], {'encoding': 'base64'}])['value']
    out = {}
    for name, v in zip(PACKS, found):
        # layout: header (8), authority (32), mint authority (32), collection (32), sold (8), supply (8), then the pack's name
        b = base64.b64decode(v['data'][0]) if v else b''
        if base58(b[72:104]) != PACK_GROUPS[0] or f' {name.title()} Pack'.encode() not in b: raise ValueError(f'the {name} candy machine changed')
        out[name] = int.from_bytes(b[112:120], 'little') - int.from_bytes(b[104:112], 'little')
    return out


def packs(k):
    """Counts for each pack type, and the type of every pack by its address."""
    kind, burnt = {}, collections.Counter()
    for collection in PACK_GROUPS:
        for a in group(k, collection):
            name = re.search(r'(\w+) Pack', a['content']['metadata'].get('name') or '')
            if not name or name[1].lower() not in PACKS: sys.exit('a pack has a name we do not know; keeping the old files')
            if a['id'] in kind: continue
            kind[a['id']] = name[1].lower()
            burnt[kind[a['id']]] += bool(a.get('burnt'))     # opening a pack burns it
    made = collections.Counter(kind.values())
    if any(made[name] <= tests for name, (_, tests) in PACKS.items()): sys.exit('some packs did not come back; keeping the old files')
    minted = {name: made[name] - tests for name, (_, tests) in PACKS.items()}
    try: total = {name: minted[name] + n for name, n in left(k).items()}
    except ValueError as e:
        print('::warning::Kept the old pack supply:', e)
        with open(os.path.join(ROOT, 'docs', 'packs.json'), encoding='utf-8') as f: total = {p['type']: p['total'] for p in json.load(f)['packs']}
    return [{'type': name, 'total': total[name], 'minted': minted[name], 'opened': burnt[name] - tests} for name, (_, tests) in PACKS.items()], kind


def history(k, collection, last):
    """Successful transactions on a pack collection since the last one counted, and the newest one's signature and slot."""
    out, before = [], None
    while True:
        page = rpc(k, 'getSignaturesForAddress', [collection, {'limit': 1000, 'commitment': 'finalized', **({'until': last[0]} if last else {}), **({'before': before} if before else {})}])
        out += page
        if len(page) < 1000: break
        before = page[-1]['signature']
    if last: out = [x for x in out if x['slot'] >= last[1] and x['signature'] != last[0]]
    return [x['signature'] for x in out if not x['err'] and x['blockTime'] >= LAUNCH], [out[0]['signature'], out[0]['slot']] if out else last


def receipt(t):
    """What one pack transaction did: which wallet, packs bought, packs opened and PX paid."""
    keys, meta = [x['pubkey'] for x in t['transaction']['message']['accountKeys']], t['meta']
    done = [x.split('Instruction: ')[1] for x in meta['logMessages'] if 'Instruction: ' in x]
    burnt, minted = done.count('Burn'), done.count('MintV1')
    px = collections.Counter()
    for sign, rows in ((-1, meta['preTokenBalances']), (1, meta['postTokenBalances'])):
        for b in rows:
            if b['mint'] == PX and b.get('owner') == keys[0]: px['spent'] -= sign * int(b['uiTokenAmount']['amount'])
    # opening a pack burns it and mints its six cards, so those mints aren't purchases
    return {'wallet': keys[0], 'bought': 0 if burnt else minted, 'opened': burnt, 'spent': 0 if burnt else max(0, px['spent']) / 1e9}


def balances(k, mint, unit):
    out, page = collections.Counter(), 1
    while True:
        rows = rpc(k, 'getTokenAccounts', {'mint': mint, 'limit': 1000, 'page': page})['token_accounts']
        for a in rows: out[a['owner']] += a['amount']
        if len(rows) < 1000: return {w: round(n / unit, 2) for w, n in out.items() if n}
        page += 1


def unbase58(address):
    n = 0
    for c in address: n = n * 58 + '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'.index(c)
    return n.to_bytes(32, 'big')


def is_person(address):
    """False for addresses only a program can control, such as trading pools. Those are never valid ed25519 points."""
    p = 2**255 - 19
    y = int.from_bytes(unbase58(address), 'little') & (2**255 - 1)
    x2 = (y * y - 1) * pow(-121665 * pow(121666, -1, p) * y * y + 1, -1, p) % p
    return x2 == 0 or pow(x2, (p - 1) // 2, p) == 1


def unclaimed(k):
    """PX earned but not claimed yet, by the wallet that holds the NFT now."""
    nfts = json.load(urllib.request.urlopen(urllib.request.Request(EARNERS, headers={'User-Agent': 'brumeswap'}), timeout=60))
    setup, ledger = (base64.b64decode(x['data'][0]) for x in rpc(k, 'getMultipleAccounts', [[REWARDS, LEDGER], {'encoding': 'base64'}])['value'])
    # setup: admin (32), token (32), NFT list (32), ledger (32), PX a day (8), start (8), end (8)
    if base58(setup[32:64]) != PX or base58(setup[96:128]) != LEDGER or len(ledger) != 3 * len(nfts): raise ValueError('the PX rewards layout changed')
    rate, start, end = (int.from_bytes(setup[i:i + 8], 'little') for i in (128, 136, 144))
    minute = int(min(time.time(), end or float('inf')) - start) // 60
    due = {a: max(0, minute - int.from_bytes(ledger[3 * i:3 * i + 3], 'little')) * rate / 1440 / 1e9 for i, a in enumerate(nfts)}
    out = collections.Counter()
    for i in range(0, len(nfts), 1000):
        for a in rpc(k, 'getAssetBatch', {'ids': nfts[i:i + 1000]}):
            if a and not a.get('burnt'): out[a['ownership']['owner']] += due[a['id']]
    if not out: raise ValueError('no NFT owners came back')
    return {w: round(n, 2) for w, n in out.items() if n >= 0.01 and w not in TEAM and is_person(w)}


def gumdrop(k):
    """Legacy PX each wallet can still claim from the Gumdrop. docs/gumdrop.json has every allocation we know of:
    wallet, amount and the account that appears on chain once it's claimed. The snapshot is final, so the list doesn't change."""
    with open(os.path.join(ROOT, 'docs', 'gumdrop.json'), encoding='utf-8') as f: rows = json.load(f)
    out = collections.Counter()
    for i in range(0, len(rows), 100):
        found = rpc(k, 'getMultipleAccounts', [[x[2] for x in rows[i:i + 100]], {'encoding': 'base64', 'dataSlice': {'offset': 0, 'length': 0}}])['value']
        for (w, n, _), v in zip(rows[i:i + 100], found):
            if not v and w not in TEAM and is_person(w): out[w] += n
    return dict(out)


def players(k, holders, kind, face):
    """Packs bought and opened and PX spent and left, by wallet. Adds only what is new to the saved counts.
    `face` has each card's number by its address, or None while it is face down."""
    path, old = os.path.join(ROOT, 'docs', 'players.json'), {'seen': {}, 'wallets': {}}
    if '--recount' not in sys.argv and os.path.exists(path):
        with open(path, encoding='utf-8') as f: old = json.load(f)
    count, seen = collections.defaultdict(collections.Counter), {}
    for w, x in old['wallets'].items(): count[w].update({f: x.get(f, 0) for f in ('bought', 'opened', 'spent')})
    # when each wallet first and last bought a pack
    first, last = ({w: x[f] for w, x in old['wallets'].items() if x.get(f)} for f in ('first', 'last'))
    # packs bought and opened in each hour (UTC) since launch, by pack type
    hours = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for h, kinds in old.get('hours', {}).items():
        for name, n in kinds.items(): hours[h][name] = list(n)
    rips = dict(old.get('rips', {}))      # the latest opened packs, by transaction
    todo = {}      # a dict, because a transaction that touches two pack collections is listed under both
    for c in PACK_GROUPS:
        new, seen[c] = history(k, c, old['seen'].get(c))
        todo.update(dict.fromkeys(new))
    def read(sig):
        t = rpc(k, 'getTransaction', [sig, {'encoding': 'jsonParsed', 'commitment': 'finalized', 'maxSupportedTransactionVersion': 1}])
        if not t: sys.exit('a pack transaction could not be read')
        keys = [x['pubkey'] for x in t['transaction']['message']['accountKeys']]
        out, kinds = receipt(t), collections.Counter(kind[x] for x in keys if x in kind)
        # a pack too new to be in the list: stop, and count it on the next refresh
        if sum(kinds.values()) < out['bought'] + out['opened']: sys.exit('a new pack is not listed yet')
        inside = [x for x in keys if x in face]
        if out['opened'] == 1 and len(inside) == 6 and len(kinds) == 1:
            rips[sig] = {'time': t['blockTime'], 'wallet': out['wallet'], 'type': next(iter(kinds)), 'cards': inside}
        return {**out, 'kinds': kinds, 'time': t['blockTime']}
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for x in pool.map(read, todo):
            w, at = x.pop('wallet'), x.pop('time')
            for name, n in x.pop('kinds').items():
                if x['bought'] or x['opened']: hours[time.strftime('%Y-%m-%dT%H', time.gmtime(at))][name][0 if x['bought'] else 1] += n
            if x['bought']: first[w], last[w] = min(at, first.get(w, at)), max(at, last.get(w, at))
            count[w].update(x)
    if not old.get('rips'):      # the first time, look back for the latest opened packs without counting them again
        try:
            recent = [x['signature'] for x in rpc(k, 'getSignaturesForAddress', [PACK_GROUPS[0], {'limit': 100, 'commitment': 'finalized'}]) if not x['err']]
            with concurrent.futures.ThreadPoolExecutor(8) as pool: list(pool.map(read, [x for x in recent if x not in todo]))
        except SystemExit as e: print('::warning::Could not look back for opened packs:', str(e).replace(k, '<key>'))
    # a card is kept by address until it is face up, then by number
    for x in rips.values(): x['cards'] = [c if isinstance(c, int) or face.get(c) is None else face[c] for c in x['cards']]
    rips = dict(sorted(rips.items(), key=lambda x: -x[1]['time'])[:RIPS])
    px, legacy = balances(k, PX, 10**9), balances(k, OLD_PX, 1)
    # Finding who holds 11,501 NFTs takes many calls, so do it once an hour and keep the last answer in between
    earned, checked = {w: x['unclaimed'] for w, x in old['wallets'].items() if x.get('unclaimed')}, old.get('unclaimedAt', 0)
    drop = {w: x['gumdrop'] for w, x in old['wallets'].items() if x.get('gumdrop')}
    if time.time() - checked > 3500:
        try: earned, drop, checked = unclaimed(k), gumdrop(k), int(time.time())
        except (SystemExit, Exception) as e: print('::warning::Kept the old unclaimed PX:', str(e).replace(k, '<key>'))
    wallets = {}
    waiting = {w for w, n in px.items() if n >= 0.01 and w not in TEAM and is_person(w)}      # may have PX but no packs yet
    waiting |= {w for w, n in legacy.items() if n >= 222 and w not in TEAM and is_person(w)}
    for w in sorted(set(holders) | waiting | set(earned) | set(drop) | {w for w, x in count.items() if x['bought'] or x['opened']}):
        row = {'bought': count[w]['bought'], 'opened': count[w]['opened'], 'spent': round(count[w]['spent'], 2), 'px': px.get(w, 0)}
        if last.get(w): row['first'], row['last'] = first[w], last[w]
        if earned.get(w): row['unclaimed'] = earned[w]
        if drop.get(w): row['gumdrop'] = drop[w]
        if legacy.get(w): row['oldPx'] = legacy[w]
        wallets[w] = row
    return {'byName': True, 'seen': seen, 'unclaimedAt': checked, 'hours': {h: {k: v for k, v in sorted(x.items())} for h, x in sorted(hours.items())}, 'rips': rips, 'wallets': wallets}


def prices():
    """Asking prices and sellers by card address, from Magic Eden's free feed, which includes Tensor.
    Optional: listings still show without them."""
    out = {}
    try:
        for offset in range(0, 2000, 100):
            req = urllib.request.Request(LISTINGS + str(offset), headers={'User-Agent': 'brumeswap'})
            rows = json.load(urllib.request.urlopen(req, timeout=20))
            for x in rows:
                price, seller = x.get('price'), x.get('seller')
                if type(price) in (int, float) and price > 0 and 'solPrice' in (x.get('priceInfo') or {}) and re.fullmatch('[1-9A-HJ-NP-Za-km-z]{32,44}', str(seller)):
                    out[x['tokenMint']] = {'price': price, 'seller': seller}
            if len(rows) < 100: break
            time.sleep(0.6)      # they allow two calls a second
    except Exception as e: print('no Magic Eden prices this time:', type(e).__name__)
    return out


def base58(b):
    n, out = int.from_bytes(b, 'big'), ''
    while n: n, r = divmod(n, 58); out = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'[r] + out
    return '1' * (len(b) - len(b.lstrip(b'\0'))) + out


def tensor_listing(b):
    """Price and seller from a Tensor listing account, if it is in SOL, open to anyone and not expired.
    Layout: 10 bytes of header, seller (32), card (32), price (8), currency (1, or 33 if not SOL), expiry (8), private buyer."""
    if len(b) < 92 or b[:8].hex() != '4ef2598aa1ddb04b' or b[82] or b[91] or int.from_bytes(b[83:91], 'little', signed=True) < time.time(): return None
    return base58(b[42:74]), {'price': int.from_bytes(b[74:82], 'little') / 1e9, 'seller': base58(b[10:42])}


def markets(k, owners):
    """Which card-holding accounts belong to a marketplace and not a player, and any Tensor prices found there."""
    with open(os.path.join(ROOT, 'docs', 'names.json'), encoding='utf-8') as f:
        out, price = {a: x['name'] for a, x in json.load(f).items() if x.get('market')}, {}
    owners = sorted(owners)
    for i in range(0, len(owners), 100):
        found = rpc(k, 'getMultipleAccounts', [owners[i:i + 100], {'encoding': 'base64', 'dataSlice': {'offset': 0, 'length': 92}}])['value']
        for a, v in zip(owners[i:i + 100], found):
            if not v or v['owner'] not in PROGRAMS: continue
            out[a] = PROGRAMS[v['owner']]
            got = tensor_listing(base64.b64decode(v['data'][0])) if v['owner'] == TENSOR else None
            if got and got[1]['price'] > 0: price[got[0]] = got[1]
    return out, price


def mover(offer):
    """The address a swap offer uses to move its cards, worked out the way Solana derives program addresses."""
    for bump in range(255, -1, -1):
        a = base58(hashlib.sha256(b'authority' + unbase58(offer) + bytes([bump]) + unbase58(SWAPS) + b'ProgramDerivedAddress').digest())
        if not is_person(a): return a


def swap_offer(b, cards):
    """One offer account: who made it, when it ends, the cards offered and the cards wanted in return.
    Card numbers count from 0 and match cards.json. `want` has a list for each card asked for: any card on the list will do.
    Layout: format, status, maker (32), first offered card (32), collection (32), number (8), expiry (8), its card number (2), then
      formats 3, 7, 9: the one card wanted
      formats 5, 6, 8, 10: mode (1, not in 5), more offered cards (address and number), cards wanted (each ending in a zero byte)
    A wanted card is a bitmap of card numbers. Formats 7 to 10 put a filter before it: types, prisma and, in 9 and 10, subtypes."""
    form, at = b[0], 116
    if form not in (3, 5, 6, 7, 8, 9, 10) or b[1] not in (0, 128, 192, 224) or base58(b[66:98]) != CARDS: raise ValueError('unknown offer format')
    def take(n):
        nonlocal at
        if at + n > len(b): raise ValueError('an offer is cut short')
        at += n
        return b[at - n:at]
    def wanted():
        ok, size = lambda c: True, 38
        if form >= 7:
            types, prisma = take(2)
            subs = int.from_bytes(take(2), 'little') if form >= 9 else 2**len(SUBTYPES) - 1
            def ok(c):
                main, _, sub = c['type'].partition(', ')
                if main in SUBTYPES: main, sub = 'Entity', main
                return types >> KINDS.index(main) & 1 and prisma >> COLORS.index(c['color']) & 1 and subs >> SUBTYPES.index(sub or 'none') & 1
            size = take(1)[0]
            if size not in (0, 38): raise ValueError('unknown card list')
        bits = int.from_bytes(take(size), 'little') if size else 2**len(cards) - 1
        ids = [i for i, c in enumerate(cards) if bits >> i & 1 and ok(c)]
        if not ids or bits >> len(cards): raise ValueError('an offer asks for cards we do not know')
        return ids
    give, mode = [(base58(b[34:66]), int.from_bytes(b[114:116], 'little'))], 0
    if form in (3, 7, 9): want = [wanted()]
    else:
        if form != 5: mode = take(1)[0]
        if mode > 3: raise ValueError('unknown offer mode')
        give += [(base58(take(32)), int.from_bytes(take(2), 'little')) for _ in range(take(1)[0])]
        want = []
        for _ in range(take(1)[0]):
            want.append(wanted())
            if take(1) != b'\0': raise ValueError('unknown offer data')
    if at != len(b) or not want: raise ValueError('unknown offer layout')
    if mode & 2: want = [sorted({i for ids in want for i in ids})]      # any one of them is enough
    return {'by': base58(b[2:34]), 'until': int.from_bytes(b[106:114], 'little', signed=True), 'give': give, 'any': bool(mode & 1), 'want': want}


def swaps(k, live, cards):
    """Offers on the game's swap board that can still be accepted."""
    held, out = {a['id']: a for a in live}, []
    for x in rpc(k, 'getProgramAccounts', [SWAPS, {'encoding': 'base64'}]):
        b = base64.b64decode(x['account']['data'][0])
        if b[0] in (4, 11): continue      # a wallet's offer count, and the board's settings
        try: o = swap_offer(b, cards)
        except (ValueError, IndexError) as e:
            print('::warning::Skipped a swap offer:', x['pubkey'], e)
            continue
        if o['until'] <= time.time(): continue
        # An offer loses a card for good once it leaves the maker's wallet or its permission to move it is taken back
        permit, ready = mover(x['pubkey']), []
        for asset, card in o['give']:
            a = held.get(asset)
            if not a or a['ownership']['owner'] != o['by'] or (((a.get('plugins') or {}).get('transfer_delegate') or {}).get('authority') or {}).get('address') != permit: continue
            if card < len(cards) and cards[card]['id'] == card_id(a): ready.append(card)
        if ready if o['any'] else len(ready) == len(o['give']): out.append({'id': x['pubkey'], **o, 'give': ready, 'any': o['any'] and len(ready) > 1})
    return sorted(out, key=lambda o: (o['until'], o['id']))


def card_id(a): return next((x['value'] for x in a['content']['metadata'].get('attributes') or [] if x['trait_type'] == 'Card ID'), None)


def build(k, live, cards):
    index = {c['id']: i for i, c in enumerate(cards)}
    held, hidden = collections.defaultdict(collections.Counter), collections.Counter()
    listed = []
    market, onchain = markets(k, {a['ownership']['owner'] for a in live})
    price = {**(prices() if market else {}), **onchain}
    for a in live:
        owner = a['ownership']['owner']
        cid = card_id(a)
        if owner in market:           # for sale, so not in a player's wallet
            listed.append({'card': index.get(cid), 'id': a['id'], 'market': market[owner], **price.get(a['id'], {})})
        elif cid in index: held[owner][index[cid]] += 1
        else: hidden[owner] += 1      # still face down
    if not held: sys.exit('no cards came back; keeping the old files')
    wallets = {w: {'hidden': hidden[w], 'cards': {str(i): n for i, n in sorted(held[w].items())}} for w in sorted(set(held) | set(hidden))}
    return {'generated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'wallets': wallets, 'listed': sorted(listed, key=lambda x: x['id'])}


def save(name, data):
    path = os.path.join(ROOT, 'docs', name)
    with open(path + '.tmp', 'w', encoding='utf-8', newline='\n') as f: json.dump(data, f, separators=(',', ':'))
    os.replace(path + '.tmp', path)


def git(*a): return subprocess.run(['git', *a], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def check(k):
    """Stop if anything git would publish looks like a secret or a private term."""
    terms = [k]
    p = os.path.join(ROOT, '.private-terms')      # ignored by git; one word per line
    if os.path.exists(p):
        with open(p, encoding='utf-8') as f: terms += [x.strip() for x in f if x.strip()]
    bad = []
    for name in git('ls-files', '--cached', '--others', '--exclude-standard').splitlines():
        with open(os.path.join(ROOT, name), 'rb') as f: text = f.read().decode('latin-1')
        if any(t.lower() in text.lower() for t in terms) or re.search(r'github_pat_\w{20}|gh[pous]_\w{20}|api-key=[0-9a-f]{8}-|PRIVATE KEY-----\n', text): bad.append(name)
    if bad: sys.exit('STOPPED: possible secret or private detail in ' + ', '.join(bad))
    print('secret check passed')


if __name__ == '__main__':
    k = key()
    if '--check' in sys.argv: check(k); sys.exit()
    with open(os.path.join(ROOT, 'docs', 'cards.json'), encoding='utf-8') as f: cards = json.load(f)
    live = [a for a in group(k, CARDS) if not a.get('burnt')]
    data, (sold, kind) = build(k, live, cards), packs(k)
    W = data['wallets'].values()
    index = {c['id']: i for i, c in enumerate(cards)}
    try:      # extra, so the rest is still published if this can't be read
        who = {'generated': data['generated'], **players(k, data['wallets'], kind, {a['id']: index.get(card_id(a)) for a in live})}
        bought, opened = (sum(x[f] for x in who['wallets'].values()) for f in ('bought', 'opened'))
        print(bought, 'packs bought and', opened, 'opened;', len(who['wallets']), 'wallets with cards, packs or PX')
        if abs(bought - sum(p['minted'] for p in sold)) > 25 or abs(opened - sum(p['opened'] for p in sold)) > 25:
            print('::warning::Player counts are drifting from the pack counts. Run update.py --recount')
        save('players.json', who)
    except (SystemExit, Exception) as e: print('::warning::Kept the old player counts:', str(e).replace(k, '<key>'))
    # Offers come and go quickly, so if they can't be read, say so and don't show old ones
    try: offers = swaps(k, live, cards)
    except (SystemExit, Exception) as e:
        print('::warning::No swap offers this time:', str(e).replace(k, '<key>'))
        offers = None
    save('swaps.json', {'generated': data['generated'], 'offers': offers})
    print('swap offers:', 'unknown' if offers is None else len(offers))
    stats = {'generated': data['generated'], 'packs': sold, 'wallets': len(W), 'listed': len(data['listed']),
             'revealed': sum(sum(w['cards'].values()) for w in W) + sum(x['card'] is not None for x in data['listed']),
             'faceDown': sum(w['hidden'] for w in W) + sum(x['card'] is None for x in data['listed'])}
    save('data.json', data); save('packs.json', stats)
    print(stats['wallets'], 'wallets,', stats['revealed'], 'cards revealed,', stats['faceDown'], 'face down,', stats['listed'], 'for sale,', sum(p['minted'] for p in sold), 'packs minted')
    check(k)
    if '--push' in sys.argv:
        git('commit', '-m', 'Update card data', '--', 'docs/data.json', 'docs/swaps.json', 'docs/packs.json', 'docs/players.json'); git('push'); print('pushed')
