import '@testing-library/jest-dom/vitest';
import { afterEach } from 'vitest';
import { cleanup } from '@testing-library/react';

// @testing-library/react's automatic cleanup only self-registers when it detects
// Jest-style globals. Vitest doesn't expose those unless `test.globals` is enabled,
// so unmount rendered components after each test explicitly to avoid DOM leaking
// between tests in the same file.
afterEach(() => {
  cleanup();
});
