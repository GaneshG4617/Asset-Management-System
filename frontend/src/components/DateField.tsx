import { useEffect, useRef, useState } from 'react';
import { displayDateToIso, formatDisplayDate, maskDateInput } from '../format';

type DateFieldProps = {
  name?: string;
  value?: string;
  defaultValue?: string;
  onChange?: (isoDate: string) => void;
  required?: boolean;
  disabled?: boolean;
  id?: string;
};

function storedIso(value?: string) {
  const trimmed = value?.trim() ?? '';
  if (!trimmed) return '';
  return /^\d{4}-\d{2}-\d{2}/.test(trimmed) ? trimmed.slice(0, 10) : '';
}

export default function DateField({
  name,
  value,
  defaultValue,
  onChange,
  required,
  disabled,
  id,
}: DateFieldProps) {
  const controlled = value !== undefined;
  const initial = storedIso(controlled ? value : defaultValue);
  const [text, setText] = useState(() => formatDisplayDate(initial, ''));
  const [iso, setIso] = useState(initial);
  const emitted = useRef(initial);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!controlled) return;
    const incoming = storedIso(value);
    if (incoming === emitted.current) return;
    emitted.current = incoming;
    setIso(incoming);
    setText(formatDisplayDate(incoming, ''));
  }, [controlled, value]);

  function syncValidity(masked: string) {
    const field = inputRef.current;
    if (!field) return;
    if (masked && !displayDateToIso(masked)) field.setCustomValidity('Enter the date as dd/mm/yyyy');
    else field.setCustomValidity('');
  }

  function commit(raw: string) {
    const masked = maskDateInput(raw);
    setText(masked);
    syncValidity(masked);
    if (!masked) {
      emitted.current = '';
      setIso('');
      onChange?.('');
      return;
    }
    const next = displayDateToIso(masked);
    if (!next) return;
    emitted.current = next;
    setIso(next);
    onChange?.(next);
  }

  function restore() {
    if (!text || displayDateToIso(text)) return;
    const fallback = controlled ? storedIso(value) : iso;
    setText(formatDisplayDate(fallback, ''));
    inputRef.current?.setCustomValidity('');
  }

  return (
    <>
      <input
        ref={inputRef}
        id={id}
        className="date-field"
        value={text}
        placeholder="dd/mm/yyyy"
        inputMode="numeric"
        autoComplete="off"
        maxLength={10}
        required={required}
        disabled={disabled}
        aria-invalid={text !== '' && !displayDateToIso(text) ? true : undefined}
        onChange={(event) => commit(event.target.value)}
        onBlur={restore}
        onInvalid={(event) => {
          if (!displayDateToIso(text)) {
            event.currentTarget.setCustomValidity('Enter the date as dd/mm/yyyy');
          }
        }}
      />
      {name ? <input type="hidden" name={name} value={iso} /> : null}
    </>
  );
}
