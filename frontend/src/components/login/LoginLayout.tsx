import type { ReactNode } from 'react';

interface LoginLayoutProps {
  hero: ReactNode;
  form: ReactNode;
}

export default function LoginLayout({ hero, form }: LoginLayoutProps) {
  return (
    <div className="login-page">
      {hero}
      <section className="login-stage">{form}</section>
    </div>
  );
}
