"""Refresh docs/data.json from the Solana blockchain. Read-only.

  python update.py          refresh the file
  python update.py --push   refresh, check for secrets, then commit and push only that file

The Helius key comes from HELIUS_KEY, or from the file named in HELIUS_KEY_FILE
(default: ../helius.api.txt). It must stay outside this folder.
"""
import collections, datetime, json, os, re, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'docs', 'data.json')
CARDS = '7bkPr1jBe9hiVfaqqv428RtJ58sH5BprMJxmB22MF4VS'   # the game's card collection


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


def build(k):
    with open(os.path.join(ROOT, 'docs', 'cards.json'), encoding='utf-8') as f:
        index = {c['id']: i for i, c in enumerate(json.load(f))}
    held, hidden, page = collections.defaultdict(collections.Counter), collections.Counter(), 1
    while True:
        items = rpc(k, 'getAssetsByGroup', {'groupKey': 'collection', 'groupValue': CARDS, 'page': page, 'limit': 1000})['items']
        for a in items:
            if a.get('burnt'): continue
            owner = a['ownership']['owner']
            cid = next((x['value'] for x in a['content']['metadata'].get('attributes') or [] if x['trait_type'] == 'Card ID'), None)
            if cid in index: held[owner][index[cid]] += 1
            else: hidden[owner] += 1      # still face down
        if len(items) < 1000: break
        page += 1
    if not held: sys.exit('no cards came back; keeping the old file')
    wallets = {w: {'hidden': hidden[w], 'cards': {str(i): n for i, n in sorted(held[w].items())}} for w in sorted(set(held) | set(hidden))}
    return {'generated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'wallets': wallets}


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
    data = build(k)
    with open(OUT + '.tmp', 'w', encoding='utf-8', newline='\n') as f: json.dump(data, f, separators=(',', ':'))
    os.replace(OUT + '.tmp', OUT)
    print(len(data['wallets']), 'wallets,', sum(sum(w['cards'].values()) for w in data['wallets'].values()), 'revealed,', sum(w['hidden'] for w in data['wallets'].values()), 'face down')
    check(k)
    if '--push' in sys.argv:
        git('commit', '-m', 'Update card data', '--', 'docs/data.json'); git('push'); print('pushed')
