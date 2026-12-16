import test from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs';
import { plan, flow, guessColors, partners, suggest, balance, isAddress, tally } from './docs/match.js';
const C = [{ color: 'ignis', type: 'Glitch', copies: 150 }, { color: 'nexus', type: 'Glitch', copies: 250 }, { color: 'ignis', type: 'Sun', copies: 600 }, { color: 'ignis', type: 'Sun', copies: 600 }, { color: 'none', type: 'Relic', copies: 100 }];
test('a deck keeps four copies and gives away other colors', () => {
  const p = plan(C, { 0: 6, 1: 3 }, ['ignis']);
  assert.deepEqual(p.spare, { 0: 2, 1: 3 }); assert.equal(p.want[0], undefined); assert.equal(p.want[2], 22); assert.equal(p.want[4], 1);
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
