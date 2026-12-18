import test from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs';
import { plan, flow, guessColors, partners, suggest, balance, isAddress, tally, holders, ask, others, extras } from './docs/match.js';
const C = [{ color: 'ignis', type: 'Glitch', copies: 150 }, { color: 'nexus', type: 'Glitch', copies: 250 }, { color: 'ignis', type: 'Sun', copies: 600 }, { color: 'ignis', type: 'Sun', copies: 600 }, { color: 'none', type: 'Relic', copies: 100 }];
test('a deck keeps four copies and gives away other colors', () => {
  const p = plan(C, { 0: 6, 1: 3 }, ['ignis']);
  assert.deepEqual(p.spare, { 0: 2, 1: 3 }); assert.equal(p.want[0], undefined); assert.equal(p.want[2], 22); assert.equal(p.want[4], 1);
});
test('extras are copies past four, and never Suns', () => {
  assert.deepEqual(extras(C, { 0: 6, 1: 4, 2: 30, 4: 5 }), { 0: 2, 4: 1 });
});
test('a collector wants one of each and spares duplicates', () => {
  const p = plan(C, { 0: 3 }, []); assert.deepEqual(p.spare, { 0: 2 }); assert.deepEqual(p.want, { 1: 1, 2: 1, 3: 1, 4: 1 });
});
test('Sun artworks share one gap', () => {
  const me = plan(C, { 2: 20 }, ['ignis']), other = plan(C, { 2: 5, 3: 5, 1: 9 }, ['nexus']);
  assert.equal(flow(C, other, me).count, 2);
});
test('bad addresses are refused', () => { assert.ok(!isAddress('0xabc')); assert.ok(!isAddress('<b>')); });
test('live data: offers never exceed what either side holds', () => {
  const cards = JSON.parse(fs.readFileSync('docs/cards.json')), W = JSON.parse(fs.readFileSync('docs/data.json')).wallets;
  assert.equal(cards.length, 300);
  for (const [a, w] of Object.entries(W)) {
    const mine = plan(cards, w.cards, guessColors(cards, w.cards));
    assert.equal(tally(cards, w.cards).total, Object.values(w.cards).reduce((x, y) => x + y, 0));
    for (const p of partners(cards, W, a, mine)) {
      for (const [i, n] of Object.entries(p.get.cards)) assert.ok(n <= W[p.address].cards[i]);
      for (const [i, n] of Object.entries(p.give.cards)) assert.ok(n <= w.cards[i]);
      const s = suggest(cards, p.get, p.give); if (Object.keys(s.get).length > 1) assert.equal(balance(cards, s.get, s.give), 'even');
      assert.equal(Object.keys(s.get).length, Object.keys(s.give).length);
    }
  }
});
test('suggestions pair similar print runs, and a requested card is always included', () => {
  const D = [{ color: 'none', type: 'Relic', copies: 100 }, { color: 'ignis', type: 'Glitch', copies: 150 }, { color: 'nexus', type: 'Glitch', copies: 150 }];
  const get = { cards: { 0: 1, 1: 1 } }, give = { cards: { 2: 1 } };
  assert.deepEqual(suggest(D, get, give), { get: { 1: 1 }, give: { 2: 1 } });
  const s = suggest(D, get, give, 4, 0); assert.deepEqual(s, { get: { 0: 1 }, give: { 2: 1 } }); assert.equal(balance(D, s.get, s.give), 'you');
});
test('live data: every holder of every card is listed, and can be asked for it', () => {
  const cards = JSON.parse(fs.readFileSync('docs/cards.json')), W = JSON.parse(fs.readFileSync('docs/data.json')).wallets;
  const plans = Object.fromEntries(Object.entries(W).map(([a, w]) => [a, plan(cards, w.cards, guessColors(cards, w.cards))]));
  for (let i = 0; i < cards.length; i++) {
    const have = Object.keys(W).filter(a => W[a].cards[i]).sort();
    assert.deepEqual(holders(cards, W, i).map(h => h.address).sort(), have);
    for (const me of Object.keys(W)) {
      const H = holders(cards, W, i, me, plans[me]);
      assert.equal(H.length, have.filter(a => a !== me).length);
      for (const h of H) {
        assert.ok(h.spare <= h.count); assert.equal(h.fit === 'unsure', h.tally.total < 12);
        const t = ask(cards, W, me, plans[me], h.address, i);
        assert.ok(t.get.cards[i] >= 1);
        for (const [x, n] of Object.entries(t.get.cards)) assert.ok(n <= W[h.address].cards[x]);
        for (const [x, n] of Object.entries(t.give.cards)) assert.ok(n <= W[me].cards[x]);
      }
    }
  }
});
test('live data: showing every wallet leaves nobody out', () => {
  const cards = JSON.parse(fs.readFileSync('docs/cards.json')), W = JSON.parse(fs.readFileSync('docs/data.json')).wallets;
  for (const [me, w] of Object.entries(W)) {
    const p = plan(cards, w.cards, guessColors(cards, w.cards)), two = partners(cards, W, me, p), all = [...two, ...others(cards, W, me, p, two)];
    assert.equal(new Set(all.map(x => x.address)).size, Object.keys(W).filter(a => a !== me && Object.keys(W[a].cards).length).length);
  }
});
test('live data: marketplaces are never treated as players', () => {
  const D = JSON.parse(fs.readFileSync('docs/data.json')), names = JSON.parse(fs.readFileSync('docs/names.json'));
  for (const [a, x] of Object.entries(names)) { assert.ok(isAddress(a) && x.name); if (x.market && D.listed) assert.ok(!D.wallets[a]); }
  for (const x of D.listed || []) {
    assert.ok(isAddress(x.id) && ['Magic Eden', 'Tensor'].includes(x.market));
    assert.ok(x.card === null || (x.card >= 0 && x.card < 300)); assert.ok(x.price === undefined || (x.price > 0 && isAddress(x.seller)));
  }
});
