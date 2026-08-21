import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from 'react';
import { createPortal } from 'react-dom';

export type SearchableOption = { value: string; label: string };

const SEARCH_AFTER = 8;

export default function SearchableSelect({
  value,
  options,
  placeholder = 'Select…',
  required,
  onChange,
  id,
  name,
}: {
  value: string;
  options: SearchableOption[];
  placeholder?: string;
  required?: boolean;
  onChange: (value: string) => void;
  id?: string;
  name?: string;
}) {
  const uniqueOptions = useMemo(() => {
    const seen = new Set<string>();
    const next: SearchableOption[] = [];
    for (const option of options) {
      if (seen.has(option.value)) continue;
      seen.add(option.value);
      next.push(option);
    }
    return next;
  }, [options]);

  const useSearch = uniqueOptions.length > SEARCH_AFTER;
  const rootRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [menuPos, setMenuPos] = useState({ top: 0, left: 0, width: 0 });

  const selected = uniqueOptions.find((option) => option.value === value);
  const display = open ? query : selected?.label ?? '';

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return uniqueOptions;
    return uniqueOptions.filter((option) => option.label.toLowerCase().includes(q));
  }, [uniqueOptions, query]);

  useLayoutEffect(() => {
    if (!open || !useSearch) return;
    function place() {
      const box = inputRef.current?.getBoundingClientRect();
      if (!box) return;
      const maxH = 260;
      const spaceBelow = window.innerHeight - box.bottom - 12;
      const openUp = spaceBelow < 140 && box.top > spaceBelow;
      setMenuPos({
        top: openUp ? Math.max(8, box.top - maxH - 6) : box.bottom + 6,
        left: box.left,
        width: box.width,
      });
    }
    place();
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);
    return () => {
      window.removeEventListener('resize', place);
      window.removeEventListener('scroll', place, true);
    };
  }, [open, useSearch, query, filtered.length]);

  useEffect(() => {
    if (!open) return;
    setActive(0);
  }, [open, query]);

  useEffect(() => {
    if (!open || !useSearch) return;
    function onPointer(event: MouseEvent) {
      const target = event.target as Node;
      if (rootRef.current?.contains(target) || listRef.current?.contains(target)) return;
      setOpen(false);
      setQuery('');
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setOpen(false);
        setQuery('');
        inputRef.current?.blur();
      }
    }
    document.addEventListener('mousedown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open, useSearch]);

  useEffect(() => {
    if (!open || !useSearch) return;
    const el = listRef.current?.querySelector<HTMLElement>('[data-active="true"]');
    el?.scrollIntoView({ block: 'nearest' });
  }, [active, open, useSearch, filtered]);

  function pick(next: string) {
    onChange(next);
    setQuery('');
    setOpen(false);
  }

  function onKeyDown(event: ReactKeyboardEvent<HTMLInputElement>) {
    if (!open && (event.key === 'ArrowDown' || event.key === 'Enter')) {
      event.preventDefault();
      setOpen(true);
      return;
    }
    if (!open) return;
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setActive((i) => Math.min(i + 1, Math.max(filtered.length - 1, 0)));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === 'Enter') {
      event.preventDefault();
      const option = filtered[active];
      if (option) pick(option.value);
    }
  }

  if (!useSearch) {
    return (
      <select id={id} name={name} required={required} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{placeholder}</option>
        {uniqueOptions.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }

  const menu = open
    ? createPortal(
        <div
          ref={listRef}
          className="searchable-select-list is-portal"
          role="listbox"
          style={{ top: menuPos.top, left: menuPos.left, width: menuPos.width }}
        >
          {filtered.length === 0 ? (
            <p className="searchable-select-empty">No matches</p>
          ) : (
            filtered.map((option, index) => (
              <button
                key={option.value}
                type="button"
                role="option"
                data-active={index === active ? 'true' : undefined}
                aria-selected={option.value === value}
                className={`${option.value === value ? 'active' : ''}${index === active ? ' is-active' : ''}`}
                onMouseEnter={() => setActive(index)}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => pick(option.value)}
              >
                {option.label}
              </button>
            ))
          )}
        </div>,
        document.body,
      )
    : null;

  return (
    <div className={`searchable-select${open ? ' is-open' : ''}`} ref={rootRef}>
      <input
        id={id}
        ref={inputRef}
        className="searchable-select-input"
        value={display}
        placeholder={placeholder}
        autoComplete="off"
        role="combobox"
        aria-expanded={open}
        aria-autocomplete="list"
        aria-required={required || undefined}
        onFocus={() => {
          setQuery('');
          setOpen(true);
        }}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
        }}
        onKeyDown={onKeyDown}
      />
      <input
        tabIndex={-1}
        aria-hidden="true"
        className="searchable-select-required"
        name={name}
        value={value}
        onChange={() => undefined}
        required={required}
      />
      {menu}
    </div>
  );
}
