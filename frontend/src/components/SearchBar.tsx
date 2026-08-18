import type { FormEvent, ReactNode } from 'react';

export default function SearchBar({
  value,
  onChange,
  placeholder,
  children,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  children?: ReactNode;
}) {
  function onSubmit(e: FormEvent) {
    e.preventDefault();
  }

  return (
    <form className="toolbar filters" onSubmit={onSubmit}>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        aria-label={placeholder}
        autoComplete="off"
        spellCheck={false}
      />
      {children}
    </form>
  );
}
