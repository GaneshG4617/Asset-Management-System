import { describe, expect, it } from 'vitest';
import { accessoriesFromForm, emptyAccessories, formatAccessories } from './accessories';

describe('accessory checklist', () => {
  it('sends an explicit object, including items that were not ticked', () => {
    const issued = emptyAccessories();
    const form = new FormData();
    form.set('charger', 'on');
    expect(accessoriesFromForm(form, issued)).toEqual({
      charger: true,
      bag: false,
      mouse: false,
    });
  });

  it('omits the field when the assignment has no recorded checklist', () => {
    expect(accessoriesFromForm(new FormData(), null)).toBeUndefined();
    expect(formatAccessories(null)).toBe('Not recorded');
    expect(formatAccessories({})).toBe('None');
  });
});
