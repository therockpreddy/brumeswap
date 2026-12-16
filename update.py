"""Refresh docs/data.json and docs/packs.json from the Solana blockchain. Read-only.

  python update.py          refresh the files
  python update.py --push   refresh, check for secrets, then commit and push only those files

The Helius key comes from HELIUS_KEY, or from the file named in HELIUS_KEY_FILE
(default: ../helius.api.txt). It must stay outside this folder.
"""
import collections, datetime, json, os, re, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
CARDS = '7bkPr1jBe9hiVfaqqv428RtJ58sH5BprMJxmB22MF4VS'   # the game's card collection
# Pack collection, estimated supply (cards on chain for that pack / 6), and test packs
# the developers minted and burned before launch, which are left out of the counts.
PACKS = {
    'basic': ('GqQycVz8bqzH1aPBoVDiJGdnv7LMZ4jaxwTZ6joGBPSK', 5491, 9),
    'foramen': ('7HqJAG96A4whnmAhtrh6vRn8F9EdQiHZ7XHJNzSnSTah', 1066, 1),
    'fulminis': ('9ftMfS6uGNq3qB93acNrnUpiV6Y5NKyNdRtpKvbVHiir', 1050, 0),
    'ignis': ('59GbbXQRhDNtMByXYosdUAbjgMw2ThCEC8hdEfeJwic1', 1029, 1),
    'nexus': ('GQVWB4AaaU1gXAwJrRorWLdLAia1h2uu7zoaqeQ65Mef', 1041, 1),
    'splendor': ('Cqc7P9hVorcpnYFgonAsuNa5vvdqndDnBx8vNMgMMBti', 1037, 1),
}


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


def packs(k):
    out = []
    for name, (collection, total, tests) in PACKS.items():
        burnt = [bool(a.get('burnt')) for a in group(k, collection)]     # opening a pack burns it
        if len(burnt) <= tests: sys.exit(f'no {name} packs came back; keeping the old files')
        out.append({'type': name, 'total': total, 'minted': len(burnt) - tests, 'opened': sum(burnt) - tests})
    return out


def build(k):
    with open(os.path.join(ROOT, 'docs', 'cards.json'), encoding='utf-8') as f:
        index = {c['id']: i for i, c in enumerate(json.load(f))}
    held, hidden = collections.defaultdict(collections.Counter), collections.Counter()
    for a in group(k, CARDS):
        if a.get('burnt'): continue
        owner = a['ownership']['owner']
        cid = next((x['value'] for x in a['content']['metadata'].get('attributes') or [] if x['trait_type'] == 'Card ID'), None)
        if cid in index: held[owner][index[cid]] += 1
        else: hidden[owner] += 1      # still face down
    if not held: sys.exit('no cards came back; keeping the old files')
    wallets = {w: {'hidden': hidden[w], 'cards': {str(i): n for i, n in sorted(held[w].items())}} for w in sorted(set(held) | set(hidden))}
    return {'generated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'wallets': wallets}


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
    data, sold = build(k), packs(k)
    W = data['wallets'].values()
    stats = {'generated': data['generated'], 'packs': sold, 'wallets': len(W), 'revealed': sum(sum(w['cards'].values()) for w in W), 'faceDown': sum(w['hidden'] for w in W)}
    save('data.json', data); save('packs.json', stats)
    print(stats['wallets'], 'wallets,', stats['revealed'], 'cards revealed,', stats['faceDown'], 'face down,', sum(p['minted'] for p in sold), 'packs minted')
    check(k)
    if '--push' in sys.argv:
        git('commit', '-m', 'Update card data', '--', 'docs/data.json', 'docs/packs.json'); git('push'); print('pushed')
