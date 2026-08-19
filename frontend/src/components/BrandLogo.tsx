import { useId } from 'react';

export default function BrandLogo({
  size = 40,
  from = '#7BAAC9',
  to = '#5a8fb0',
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
      <rect x="7" y="8.2" width="26" height="18.2" rx="2.4" fill="#fff" />
      <rect x="9.1" y="10.3" width="21.8" height="13.8" rx="1.3" fill="#1f3f54" />
      <rect x="11.4" y="13" width="10.2" height="1.9" rx="0.95" fill="#c9e7f2" />
      <rect x="11.4" y="16.4" width="7.4" height="1.9" rx="0.95" fill="#7baac9" />
      <rect x="11.4" y="19.8" width="8.8" height="1.9" rx="0.95" fill="#c9e7f2" />
      <rect x="23.4" y="12.8" width="5.5" height="7.4" rx="1.1" fill="#fff" />
      <circle cx="26.15" cy="14.7" r="0.75" fill="#1f3f54" />
      <rect x="24.6" y="16.6" width="3.1" height="1.1" rx="0.55" fill="#7baac9" />
      <rect x="24.6" y="18.3" width="2.3" height="1.1" rx="0.55" fill="#c9e7f2" />
      <rect x="18.2" y="26.4" width="3.6" height="3" fill="#fff" />
      <rect x="12.4" y="29.2" width="15.2" height="2.5" rx="1.25" fill="#fff" />
    </svg>
  );
}
