import { describe, expect, it } from 'vitest';
import { matchesSearch } from './search';

describe('matchesSearch', () => {
  it('matches everything when the search term is empty', () => {
    expect(matchesSearch('', ['anything'])).toBe(true);
    expect(matchesSearch('   ', ['anything'])).toBe(true);
  });

  it('matches case-insensitively against any provided value', () => {
    expect(matchesSearch('dell', ['Dell', 'Latitude'])).toBe(true);
    expect(matchesSearch('DELL', ['dell laptop'])).toBe(true);
  });

  it('matches a substring, not just a whole value', () => {
    expect(matchesSearch('lap', ['Laptop'])).toBe(true);
  });

  it('returns false when no value contains the term', () => {
    expect(matchesSearch('desktop', ['Laptop', 'Monitor'])).toBe(false);
  });

  it('treats underscores as spaces so raw enum values are still findable', () => {
    expect(matchesSearch('under repair', ['UNDER_REPAIR'])).toBe(true);
    expect(matchesSearch('under_repair', ['UNDER_REPAIR'])).toBe(true);
  });

  it('ignores null, undefined, and numeric values without throwing', () => {
    expect(matchesSearch('42', [null, undefined, 42])).toBe(true);
    expect(matchesSearch('missing', [null, undefined])).toBe(false);
  });
});
