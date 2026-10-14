import { expect, test, type Page } from '@playwright/test';

const ADMIN_EMAIL = 'staging-admin@example.com';
const ADMIN_PASSWORD = 'StagingPass123!';
const NEXT_PASSWORD = 'StagingNext123!';

async function tokenOf(page: Page) {
  return page.evaluate(() => localStorage.getItem('token'));
}

async function choose(page: Page, label: string, option: RegExp) {
  const select = page.locator('label').filter({ hasText: label }).locator('select');
  const value = await select.locator('option', { hasText: option }).getAttribute('value');
  if (!value) throw new Error(`No ${label} option matches ${option}`);
  await select.selectOption(value);
}

test('staging workflows keep accessory records consistent', async ({ page, request }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill(ADMIN_EMAIL);
  await page.getByLabel('Password', { exact: true }).fill('wrong-password');
  await page.getByRole('button', { name: 'Sign In' }).click();
  await expect(page.getByRole('alert')).toContainText('Incorrect email or password');
  await expect(page.getByRole('alert')).not.toContainText('does not exist');

  await page.getByLabel('Password', { exact: true }).fill(ADMIN_PASSWORD);
  await page.getByRole('button', { name: 'Sign In' }).click();
  await expect(page.getByRole('link', { name: 'Assignments', exact: true })).toBeVisible();

  const anonymous = await request.get('/api/auth/me');
  expect(anonymous.status()).toBe(401);

  const token = await tokenOf(page);
  expect(token).toBeTruthy();
  const badAccessory = await request.post('/api/assignments', {
    headers: { Authorization: `Bearer ${token}` },
    data: {
      asset_id: 1,
      employee_id: 1,
      assigned_date: '2026-10-14',
      accessories: { keyboard: true },
    },
  });
  expect(badAccessory.status()).toBe(422);

  await page.goto('/employees');
  await page.getByRole('button', { name: 'Edit Rahul Sharma' }).click();
  await page.locator('form.form-grid').getByLabel('Status').selectOption('Inactive');
  await expect(page.getByRole('heading', { name: 'Cannot set this employee Inactive' })).toBeVisible();
  await page.getByRole('button', { name: 'OK' }).click();

  await page.goto('/assignments');
  await page.getByRole('button', { name: 'Assign asset' }).click();
  await choose(page, 'Available asset', /AST-KEY-00010/);
  await choose(page, 'Employee', /EMP00148/);
  await page.getByRole('checkbox', { name: 'Charger', exact: true }).check();
  await page.getByRole('checkbox', { name: 'Bag', exact: true }).check();
  await expect(page.getByRole('checkbox', { name: 'Mouse', exact: true })).not.toBeChecked();
  await page.getByRole('button', { name: 'Assign', exact: true }).click();
  const assignedKeyboard = page.getByRole('row', { name: /AST-KEY-00010/ }).filter({ hasText: 'Current' });
  await expect(assignedKeyboard).toHaveCount(1);
  await assignedKeyboard.getByRole('cell', { name: /AST-KEY-00010/ }).click();
  await expect(page.getByText('Accessories issued: Charger, Bag')).toBeVisible();

  await page.getByRole('button', { name: 'Return' }).click();
  await expect(page.getByRole('checkbox', { name: 'Charger', exact: true })).toBeChecked();
  await expect(page.getByRole('checkbox', { name: 'Bag', exact: true })).toBeChecked();
  await page.getByRole('checkbox', { name: 'Bag', exact: true }).uncheck();
  await page.getByRole('button', { name: 'Confirm return' }).click();
  const newestHistory = page.locator('.timeline li p').first();
  await expect(newestHistory).toContainText('Missing: Bag');
  const recordedReturn = await newestHistory.innerText();

  const keyboardId = Number(new URL(page.url()).pathname.split('/').pop());
  const repeat = await request.post('/api/returns', {
    headers: { Authorization: `Bearer ${await tokenOf(page)}` },
    data: {
      asset_id: keyboardId,
      return_date: '2026-10-14',
      accessories: { charger: true, bag: false, mouse: false },
    },
  });
  expect(repeat.ok()).toBeFalsy();
  await page.reload();
  await expect(page.locator('.timeline li p').first()).toHaveText(recordedReturn);
  await expect(page.getByText('Accessories issued: Charger, Bag')).toHaveCount(0);

  await page.goto('/assets');
  await page.getByRole('link', { name: 'AST-MON-00023', exact: true }).click();
  await page.getByRole('button', { name: 'Return' }).click();
  await expect(page.getByText('No accessory checklist was recorded')).toBeVisible();
  await page.getByRole('button', { name: 'Confirm return' }).click();
  await expect(page.getByText('No accessory checklist was recorded')).toHaveCount(0);

  await page.goto('/assignments');
  await page.getByRole('button', { name: 'Assign asset' }).click();
  await choose(page, 'Available asset', /AST-MON-00023/);
  await choose(page, 'Employee', /EMP00201/);
  await page.getByRole('checkbox', { name: 'Charger', exact: true }).check();
  await page.getByRole('checkbox', { name: 'Bag', exact: true }).check();
  await page.getByRole('button', { name: 'Assign', exact: true }).click();
  const assignedMonitor = page.getByRole('row', { name: /AST-MON-00023/ }).filter({ hasText: 'Current' });
  await expect(assignedMonitor).toHaveCount(1);
  await assignedMonitor.getByRole('cell', { name: /AST-MON-00023/ }).click();
  await expect(page.getByText('Accessories issued: Charger, Bag')).toBeVisible();
  await page.getByRole('button', { name: 'Reassign' }).click();
  await choose(page, 'Employee', /EMP00148/);
  await page.getByRole('button', { name: 'Confirm reassign' }).click();
  await expect(page.getByText(/Reassigned from/).first()).toBeVisible();
  await expect(page.getByText('Accessories issued: Charger, Bag')).toBeVisible();
  await expect(page.getByText(/Priya Shah/).first()).toBeVisible();

  const oldToken = await tokenOf(page);
  await page.goto('/settings');
  await page.locator('input[name="current_password"]').fill(ADMIN_PASSWORD);
  await page.locator('input[name="new_password"]').fill(NEXT_PASSWORD);
  await page.getByRole('button', { name: 'Update password' }).click();
  await expect(page.getByText('Password changed.')).toBeVisible();
  const stale = await request.get('/api/auth/me', {
    headers: { Authorization: `Bearer ${oldToken}` },
  });
  expect(stale.status()).toBe(401);
  const current = await request.get('/api/auth/me', {
    headers: { Authorization: `Bearer ${await tokenOf(page)}` },
  });
  expect(current.ok()).toBeTruthy();
});
