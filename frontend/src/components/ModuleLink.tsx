import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import type { ModuleKey } from '../types';

/**
 * A link into another module's page. Someone without read access to that module
 * sees plain text instead of a link that would only send them away.
 */
export default function ModuleLink({
  module,
  to,
  className,
  children,
}: {
  module: ModuleKey;
  to: string;
  className?: string;
  children: ReactNode;
}) {
  const { canRead } = useAuth();
  if (!canRead(module)) {
    return className ? <span className={className}>{children}</span> : <>{children}</>;
  }
  return (
    <Link className={className} to={to}>
      {children}
    </Link>
  );
}
