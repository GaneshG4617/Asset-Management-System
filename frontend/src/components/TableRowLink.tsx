import { useNavigate } from 'react-router-dom';
import type { KeyboardEvent, MouseEvent, ReactNode } from 'react';
import { useAuth } from '../auth/AuthContext';
import type { ModuleKey } from '../types';

function isInteractive(target: EventTarget | null) {
  return target instanceof Element && Boolean(target.closest('a, button, input, select, textarea, label'));
}

export default function TableRowLink({
  to,
  module,
  children,
}: {
  to: string;
  /** The module the row opens. Without read access to it the row is not clickable. */
  module?: ModuleKey;
  children: ReactNode;
}) {
  const navigate = useNavigate();
  const { canRead } = useAuth();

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

  if (module && !canRead(module)) return <tr>{children}</tr>;

  return (
    <tr className="table-row-link" tabIndex={0} onClick={onClick} onKeyDown={onKeyDown}>
      {children}
    </tr>
  );
}
