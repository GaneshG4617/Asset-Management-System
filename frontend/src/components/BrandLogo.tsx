import { useId } from 'react';

export default function BrandLogo({
  size = 40,
  from = '#7BAAC9',
  to = '#7BAAC9',
}: {
  size?: number;
  from?: string;
  to?: string;
}) {
  const id = useId().replace(/:/g, '');
  const gradientId = `ams-mark-${id}`;

  return (
    <svg
      className="brand-logo"
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <linearGradient id={gradientId} x1="8" y1="4" x2="34" y2="38" gradientUnits="userSpaceOnUse">
          <stop stopColor={from} />
          <stop offset="1" stopColor={to} />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="11" fill={`url(#${gradientId})`} />
      <path d="M20 9.2 30.2 15.1 20 21 9.8 15.1 20 9.2Z" fill="#fff" />
      <path d="M9.8 15.1 20 21v10.2L9.8 25.3V15.1Z" fill="#fff" fillOpacity="0.38" />
      <path d="M20 21 30.2 15.1v10.2L20 31.2V21Z" fill="#fff" fillOpacity="0.68" />
    </svg>
  );
}
