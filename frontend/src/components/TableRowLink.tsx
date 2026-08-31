import { useNavigate } from 'react-router-dom';
import type { KeyboardEvent, MouseEvent, ReactNode } from 'react';

function isInteractive(target: EventTarget | null) {
  return target instanceof Element && Boolean(target.closest('a, button, input, select, textarea, label'));
}

export default function TableRowLink({ to, children }: { to: string; children: ReactNode }) {
  const navigate = useNavigate();

  function open(newTab: boolean) {
    if (newTab) {
      window.open(to, '_blank', 'noopener,noreferrer');
      return;
    }
    navigate(to);
  }

  function onClick(e: MouseEvent<HTMLTableRowElement>) {
    if (e.button !== 0 || isInteractive(e.target)) return;
    e.preventDefault();
    open(e.metaKey || e.ctrlKey);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTableRowElement>) {
    if (isInteractive(e.target)) return;
    if (e.key !== 'Enter' && e.key !== ' ') return;
    e.preventDefault();
    open(e.metaKey || e.ctrlKey);
  }

  return (
    <tr className="table-row-link" tabIndex={0} onClick={onClick} onKeyDown={onKeyDown}>
      {children}
    </tr>
  );
}
