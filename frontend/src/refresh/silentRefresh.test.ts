import { describe, expect, it } from 'vitest';
import { shouldPauseSilentRefresh } from './silentRefresh';

describe('shouldPauseSilentRefresh', () => {
  it('pauses while a text field is focused', () => {
    const input = document.createElement('input');
    document.body.appendChild(input);
    input.focus();
    expect(shouldPauseSilentRefresh(document)).toBe(true);
    input.remove();
  });

  it('pauses while a modal is open', () => {
    const modal = document.createElement('div');
    modal.className = 'modal-backdrop';
    document.body.appendChild(modal);
    expect(shouldPauseSilentRefresh(document)).toBe(true);
    modal.remove();
  });

  it('runs when the page is idle', () => {
    expect(shouldPauseSilentRefresh(document)).toBe(false);
  });
});
