// Works out what two wallets could trade. Holdings are { cardIndex: count }.
export const COLORS = ['foramen', 'fulminis', 'ignis', 'nexus', 'splendor'];
export const COPIES = 4;   // most copies of a card a deck may hold (Suns have no limit)
export const SUNS = 22;    // Suns a 60-card deck wants, split between its colors

const isSun = c => c.type === 'Sun';

export function tally(cards, held) {
  const t = Object.fromEntries([...COLORS, 'none'].map(k => [k, 0]));
  let total = 0;
  for (const [i, n] of Object.entries(held)) { t[cards[i].color] += n; total += n; }
  return { ...t, total };
}

// A wallet leans toward a color when at least a third of its cards are that color.
export function guessColors(cards, held) {
  const t = tally(cards, held);
  return t.total < 12 ? [] : COLORS.filter(k => t[k] / t.total >= 1 / 3);
}

// With colors: building a deck. Without: collecting one of every card.
export function plan(cards, held, colors) {
  const want = {}, spare = {}, sunGap = {}, sunExtra = {};
  if (colors.length) for (const k of colors) {
    const have = cards.reduce((s, c, i) => s + (isSun(c) && c.color === k ? held[i] || 0 : 0), 0);
    const aim = Math.ceil(SUNS / colors.length);
    sunGap[k] = Math.max(0, aim - have); sunExtra[k] = Math.max(0, have - aim);
  }
  cards.forEach((c, i) => {
    const n = held[i] || 0; let w = 0, s = 0;
    if (!colors.length) { w = n ? 0 : 1; s = Math.max(0, n - 1); }
    else if (c.color === 'none') { w = n ? 0 : 1; s = Math.max(0, n - COPIES); }
    else if (!colors.includes(c.color)) s = n;
    else if (isSun(c)) { w = sunGap[c.color]; s = Math.min(n, sunExtra[c.color]); }
    else { w = Math.max(0, COPIES - n); s = Math.max(0, n - COPIES); }
    if (w) want[i] = w; if (s) spare[i] = s;
  });
  return { want, spare, sunGap, sunExtra };
}

// Cards that can go from one plan to another: { cards: {i: n}, count }.
export function flow(cards, from, to) {
  const out = {}; let count = 0; const left = {};
  for (const i of Object.keys(from.spare)) {
    const n = Math.min(from.spare[i], to.want[i] || 0); if (!n) continue;
    out[i] = n; const c = cards[i];
    if (!isSun(c)) { count += n; continue; }
    // several Sun artworks share one gap, so cap them together
    const cap = Math.min(to.sunGap[c.color] ?? Infinity, from.sunExtra[c.color] ?? Infinity);
    left[c.color] ??= cap; const take = Math.min(n, left[c.color]); left[c.color] -= take; count += take;
  }
  return { cards: out, count };
}

export function partners(cards, wallets, me, myPlan, mustHave) {
  const list = [];
  for (const [address, w] of Object.entries(wallets)) {
    if (address === me) continue;
    const colors = guessColors(cards, w.cards), p = plan(cards, w.cards, colors);
    const get = flow(cards, p, myPlan), give = flow(cards, myPlan, p);
    if (mustHave != null ? !(p.spare[mustHave]) : !(get.count && give.count)) continue;
    list.push({ address, colors, get, give, even: Math.min(get.count, give.count) });
  }
  return list.sort((a, b) => b.even - a.even || b.get.count + b.give.count - a.get.count - a.give.count || (a.address < b.address ? -1 : 1));
}

// A starting offer: one-for-one pairs with the same print run, scarcest first, Suns last.
// mustHave is always included, paired with whatever is closest to it. If nothing pairs
// evenly, offer the single closest pair and let balance() say who it favors.
export function suggest(cards, get, give, size = 4, mustHave) {
  const line = f => Object.keys(f.cards).map(Number)
    .sort((a, b) => isSun(cards[a]) - isSun(cards[b]) || cards[a].copies - cards[b].copies || a - b);
  const gap = (a, b) => Math.max(cards[a].copies, cards[b].copies) / Math.min(cards[a].copies, cards[b].copies);
  const left = line(give), out = { get: {}, give: {} };
  const wants = line(get).sort((a, b) => (b === mustHave) - (a === mustHave));
  for (const g of wants) {
    if (Object.keys(out.get).length === size || !left.length) break;
    const v = left.reduce((x, y) => gap(g, y) < gap(g, x) ? y : x);
    if (gap(g, v) > 1 && g !== mustHave) continue;
    out.get[g] = 1; out.give[v] = 1; left.splice(left.indexOf(v), 1);
  }
  if (!Object.keys(out.get).length && wants.length && left.length) {
    const [g, v] = wants.flatMap(g => left.map(v => [g, v])).reduce((x, y) => gap(...y) < gap(...x) ? y : x);
    out.get[g] = 1; out.give[v] = 1;
  }
  return out;
}

// Compares both sides by scarcity alone: a card with half the copies counts double.
export function balance(cards, get, give) {
  const worth = o => Object.entries(o).reduce((s, [i, n]) => s + n / cards[i].copies, 0), a = worth(get), b = worth(give);
  if (!a || !b) return null;
  return a / b > 1.15 ? 'you' : b / a > 1.15 ? 'them' : 'even';
}

export const isAddress = s => /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(s);
