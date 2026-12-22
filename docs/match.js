// Works out what two wallets could trade. Holdings are { cardIndex: count }.
export const COLORS = ['foramen', 'fulminis', 'ignis', 'nexus', 'splendor'];
export const COPIES = 4;   // most copies of a card a deck may hold (Suns have no limit)
export const SUNS = 22;    // Suns a 60-card deck wants, split between its colors

const FEW = 12;            // below this many cards, don't guess what a wallet is building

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
  return t.total < FEW ? [] : COLORS.filter(k => t[k] / t.total >= 1 / 3);
}

// Copies beyond what any one deck can hold. Suns have no limit, so they never count.
export const extras = (cards, held) => Object.fromEntries(Object.entries(held)
  .filter(([i, n]) => n > COPIES && !isSun(cards[i])).map(([i, n]) => [i, n - COPIES]));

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


// ---- Who holds a card ----

const gap = (cards, a, b) => Math.max(cards[a].copies, cards[b].copies) / Math.min(cards[a].copies, cards[b].copies);
// Orders cards by how close their print run is to card i, Suns last.
const nearest = (cards, i, list) => list.sort((a, b) =>
  isSun(cards[a]) - isSun(cards[b]) || gap(cards, i, a) - gap(cards, i, b));

// Guesses why a wallet could or couldn't part with card i.
export function reason(cards, held, colors, spare, i) {
  const c = cards[i];
  if (spare) return !colors.length ? 'duplicate' : c.color !== 'none' && !colors.includes(c.color) ? 'outside' : isSun(c) ? 'suns' : 'extra';
  if (!colors.length) return 'only';
  return c.color === 'none' ? 'relic' : isSun(c) ? 'needs-suns' : 'building';
}

// Everyone holding card i, most promising first. Without a wallet (me, myPlan) it says who may
// have a spare and what they may want back. With one, `back` lists only your own spares.
//   fit: 'even'   they may spare it, and a spare of yours has a matching print run
//        'spare'  they may spare it (and, with a wallet, nothing of yours matches evenly)
//        'unsure' they show too few cards to guess
//        'using'  every copy looks in use
export function holders(cards, wallets, i, me, myPlan) {
  const list = [];
  for (const [address, w] of Object.entries(wallets)) {
    const count = w.cards[i]; if (!count || address === me) continue;
    const colors = guessColors(cards, w.cards), p = plan(cards, w.cards, colors), spare = p.spare[i] || 0;
    const ids = Object.keys(myPlan ? flow(cards, myPlan, p).cards : p.want).map(Number).filter(x => x !== i);
    // with no wallet, lead with cards they already run some copies of: the clearest sign of a want
    const back = nearest(cards, i, ids.sort((a, b) => (w.cards[b] || 0) - (w.cards[a] || 0) || a - b));
    const even = back.filter(x => gap(cards, i, x) <= 1.15);
    list.push({ address, count, spare, colors, hidden: w.hidden || 0, tally: tally(cards, w.cards), plan: p, back, even,
      why: reason(cards, w.cards, colors, spare, i), fit: tally(cards, w.cards).total < FEW ? 'unsure' : !spare ? 'using' : myPlan && even.length ? 'even' : 'spare' });
  }
  const rank = { even: 0, spare: 1, unsure: 2, using: 3 };
  return list.sort((a, b) => rank[a.fit] - rank[b.fit] || (myPlan ? !!b.back.length - !!a.back.length : 0)
    || b.spare - a.spare || b.tally.total - a.tally.total || (a.address < b.address ? -1 : 1));
}

// One trade partner with card i always on the table, even if they seem to be using it (`stretch`)
// or you didn't seem to need it. If none of your spares fit them, all your spares are offered (`loose`).
export function ask(cards, wallets, me, myPlan, address, i) {
  const held = wallets[address].cards, colors = guessColors(cards, held), p = plan(cards, held, colors), stretch = !p.spare[i];
  const get = flow(cards, { ...p, spare: { ...p.spare, [i]: p.spare[i] || held[i] } }, { ...myPlan, want: { ...myPlan.want, [i]: myPlan.want[i] || 1 } });
  get.count = Math.max(1, get.count);
  const { [i]: _, ...spare } = myPlan.spare, mine = { ...myPlan, spare }, give = flow(cards, mine, p), loose = !give.count;
  if (loose) give.cards = spare;
  return { address, colors, get, give, even: Math.min(get.count, give.count), stretch, loose };
}

// Wallets with no two-way trade, for when someone wants to see everybody. `list` is who is already shown.
export function others(cards, wallets, me, myPlan, list) {
  const shown = new Set(list.map(p => p.address)), out = [];
  for (const [address, w] of Object.entries(wallets)) {
    if (address === me || shown.has(address) || !Object.keys(w.cards).length) continue;
    const colors = guessColors(cards, w.cards), p = plan(cards, w.cards, colors);
    const get = flow(cards, p, myPlan), give = flow(cards, myPlan, p), loose = !give.count;
    if (loose) give.cards = { ...myPlan.spare };
    out.push({ address, colors, get, give, even: 0, oneWay: true, loose });
  }
  return out.sort((a, b) => b.get.count - a.get.count || b.give.count - a.give.count || (a.address < b.address ? -1 : 1));
}

// ---- Swap offers ----

// The cards this wallet could hand over to accept an offer, one for each card asked for, or null if it can't.
// `want` lists the cards that would do for each one, and the same copy can't be used twice.
export function payment(offer, held) {
  const used = {}, paid = offer.want.map(() => null);
  const place = (slot, tried) => offer.want[slot].some(i => {
    if (!held[i] || tried.has(i)) return false;
    tried.add(i);
    if ((used[i] ||= []).length < held[i]) { used[i].push(slot); paid[slot] = i; return true; }
    // every copy is taken, so see if one of those slots can use another card
    return used[i].some((other, j) => { if (!place(other, tried)) return false; used[i][j] = slot; paid[slot] = i; return true; });
  });
  return offer.want.every((_, slot) => place(slot, new Set())) ? paid : null;
}

// What an offer means for a wallet with this plan: can it pay at all, can it pay with spares alone,
// and which of the offered cards does it need?
//   fit: 'good'  needs a card on offer and can pay with spares
//        'can'   can pay, but only with a card it wants to keep, or for cards it doesn't need
//        null    doesn't have the cards
export function judge(offer, held, myPlan) {
  const spare = payment(offer, myPlan.spare), pay = spare || payment(offer, held), need = offer.give.filter(i => myPlan.want[i]);
  return { pay, spare: !!spare, need, fit: !pay ? null : spare && need.length ? 'good' : 'can' };
}

// Starting from what you can spare: for each such card, how many wallets may want it, what they may give for it
// (card: the wallets that could), and the open swap offers it would pay for alone. Wallets with too few cards to read are skipped.
export function fetches(cards, wallets, offers, me, myPlan) {
  const out = {};
  for (const i of Object.keys(myPlan.spare)) out[i] = { wants: 0, gets: {}, offers: offers.filter(o => o.by !== me && o.want.length === 1 && o.want[0].includes(+i)) };
  for (const [address, w] of Object.entries(wallets)) {
    if (address === me || tally(cards, w.cards).total < FEW) continue;
    const p = plan(cards, w.cards, guessColors(cards, w.cards)), back = Object.keys(flow(cards, p, myPlan).cards);
    for (const i of Object.keys(flow(cards, myPlan, p).cards)) {
      out[i].wants++;
      for (const x of back) if (x !== i) (out[i].gets[x] ||= []).push(address);
    }
  }
  return out;
}

// How a card compares by print run with the one you'd give for it
export const against = (cards, give, get) => gap(cards, give, get) <= 1.15 ? 'even' : cards[get].copies > cards[give].copies ? 'common' : 'rare';
