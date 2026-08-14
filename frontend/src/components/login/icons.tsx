import type { ReactNode } from 'react';

function Svg({ children }: { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  );
}

export function IconInventory() {
  return (
    <Svg>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2" />
      <path d="M8 9.5h8M8 13h5" />
    </Svg>
  );
}

export function IconAssign() {
  return (
    <Svg>
      <circle cx="9" cy="8" r="3" />
      <path d="M3.8 18.5a5.2 5.2 0 0 1 10.4 0M16.8 11.2a2.8 2.8 0 1 0-1-5.4M20.5 18.5a4.8 4.8 0 0 0-3.8-4.7" />
    </Svg>
  );
}

export function IconRepair() {
  return (
    <Svg>
      <path d="M14.5 6.2a4.2 4.2 0 0 0-6.8 4.7L4 14.6l2.4 2.4 3.7-3.7a4.2 4.2 0 0 0 4.4-7.1Z" />
      <path d="m13.2 10.8 6.3 6.3" />
    </Svg>
  );
}

export function IconLifecycle() {
  return (
    <Svg>
      <path d="M7 7.2A6.5 6.5 0 0 1 18.4 10M17 16.8A6.5 6.5 0 0 1 5.6 14" />
      <path d="M18.4 6.2v4h-4M5.6 17.8v-4h4" />
    </Svg>
  );
}

export function IconAudit() {
  return (
    <Svg>
      <path d="M8 4.5h6.2L18.5 9v10.5a1.5 1.5 0 0 1-1.5 1.5H8A1.5 1.5 0 0 1 6.5 19.5v-13A2 2 0 0 1 8 4.5Z" />
      <path d="M14.2 4.6V9h4.2M9 13h6M9 16.5h4" />
    </Svg>
  );
}

export function IconSearch() {
  return (
    <Svg>
      <circle cx="11" cy="11" r="6.2" />
      <path d="m16 16 4 4" />
    </Svg>
  );
}

export function IconMail() {
  return (
    <Svg>
      <rect x="3.5" y="5.5" width="17" height="13" rx="2" />
      <path d="m4 7.2 8 6.1 8-6.1" />
    </Svg>
  );
}

export function IconLock() {
  return (
    <Svg>
      <rect x="5" y="11" width="14" height="9" rx="2" />
      <path d="M8 11V8.2a4 4 0 0 1 8 0V11" />
    </Svg>
  );
}

export function IconEye() {
  return (
    <Svg>
      <path d="M2.6 12s3.5-7 9.4-7 9.4 7 9.4 7-3.5 7-9.4 7-9.4-7-9.4-7Z" />
      <circle cx="12" cy="12" r="2.4" />
    </Svg>
  );
}

export function IconEyeOff() {
  return (
    <Svg>
      <path d="m3 3 18 18M9.9 5.1A10 10 0 0 1 12 4.9c6 0 9.4 7.1 9.4 7.1a15 15 0 0 1-3.1 4M6.2 6.5A16 16 0 0 0 2.6 12S6 19.1 12 19.1c1.4 0 2.6-.3 3.7-.8" />
      <path d="M9.9 9.9A2.4 2.4 0 0 0 12 14.4c.4 0 .8-.1 1.1-.3" />
    </Svg>
  );
}

export function IconAlert() {
  return (
    <Svg>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 8.2v4.4M12 16.2h.01" />
    </Svg>
  );
}

export function IconShield() {
  return (
    <Svg>
      <path d="M12 3.5 5.5 6.2v5.3c0 4.1 2.8 6.9 6.5 8.2 3.7-1.3 6.5-4.1 6.5-8.2V6.2L12 3.5Z" />
      <path d="m9.2 12 1.9 1.9 3.7-3.8" />
    </Svg>
  );
}
