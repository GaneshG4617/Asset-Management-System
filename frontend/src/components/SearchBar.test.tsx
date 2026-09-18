import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import SearchBar from './SearchBar';

describe('SearchBar', () => {
  it('renders the current value and placeholder', () => {
    render(<SearchBar value="dell" onChange={() => {}} placeholder="Search assets" />);
    expect(screen.getByPlaceholderText('Search assets')).toHaveValue('dell');
  });

  it('calls onChange with the new text as the user types', async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<SearchBar value="" onChange={onChange} placeholder="Search assets" />);
    await user.type(screen.getByPlaceholderText('Search assets'), 'ab');
    expect(onChange).toHaveBeenCalledWith('a');
    expect(onChange).toHaveBeenCalledWith('b');
    expect(onChange).toHaveBeenCalledTimes(2);
  });

  it('renders children such as filter menus alongside the input', () => {
    render(
      <SearchBar value="" onChange={() => {}} placeholder="Search assets">
        <button type="button">Status filter</button>
      </SearchBar>,
    );
    expect(screen.getByRole('button', { name: 'Status filter' })).toBeInTheDocument();
  });

  it('never submits the form (search is purely client-side, live-as-you-type)', () => {
    render(<SearchBar value="" onChange={() => {}} placeholder="Search assets" />);
    const form = screen.getByPlaceholderText('Search assets').closest('form');
    expect(form).not.toBeNull();
    const submitEvent = new Event('submit', { bubbles: true, cancelable: true });
    form!.dispatchEvent(submitEvent);
    expect(submitEvent.defaultPrevented).toBe(true);
  });
});
