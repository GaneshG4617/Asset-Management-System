import { useEffect, useMemo, useRef, useState } from 'react';

export type FilterOption = { value: string; label: string };

const SEARCH_AFTER = 8;

export default function FilterMenu({
  label,
  value,
  options,
  onChange,
  disabled,
}: {
  label: string;
  value: string;
  options: FilterOption[];
  onChange: (value: string) => void;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const selected = options.find((option) => option.value === value)?.label ?? value;
  const useSearch = options.length > SEARCH_AFTER;
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options;
    return options.filter((option) => option.label.toLowerCase().includes(q));
  }, [options, query]);

  useEffect(() => {
    if (!open) {
      setQuery('');
      return;
    }
    if (useSearch) searchRef.current?.focus();
    function onPointer(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false);
    }
    document.addEventListener('mousedown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open, useSearch]);

  return (
    <div className="filter-menu" ref={rootRef}>
      <button
        type="button"
        className={`btn filter-menu-toggle${open ? ' is-open' : ''}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={label}
        disabled={disabled}
        onClick={() => setOpen((next) => !next)}
      >
        <span>{label}</span>
        <strong>{selected}</strong>
      </button>
      {open ? (
        <div className="filter-menu-list" role="listbox" aria-label={label}>
          {useSearch ? (
            <input
              ref={searchRef}
              className="filter-menu-search"
              value={query}
              placeholder="Type to search"
              autoComplete="off"
              onChange={(e) => setQuery(e.target.value)}
              onClick={(e) => e.stopPropagation()}
            />
          ) : null}
          {filtered.length === 0 ? (
            <p className="searchable-select-empty">No matches</p>
          ) : (
            filtered.map((option) => (
              <button
                key={option.value}
                type="button"
                role="option"
                aria-selected={option.value === value}
                className={option.value === value ? 'active' : ''}
                onClick={() => {
                  setOpen(false);
                  onChange(option.value);
                }}
              >
                {option.label}
              </button>
            ))
          )}
        </div>
      ) : null}
    </div>
  );
}
