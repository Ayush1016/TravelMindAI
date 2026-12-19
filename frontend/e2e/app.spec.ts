import { expect, test } from '@playwright/test';

test('TravelMind AI full E2E: auth, trip, AI itinerary, edit/delete, map/streetview, transport/hotels, budget, saved, PDF, mobile', async ({ page }) => {
  // 1. Application loads
  await page.goto('/');
  await expect(page.getByText('TravelMind AI')).toBeVisible();

  // 2. User registration & login
  await page.getByRole('button', { name: 'Register' }).click();
  const uniqueEmail = `e2e_${Date.now()}@example.com`;
  await page.getByPlaceholder('Alex Traveler').fill('E2E Traveler');
  await page.getByPlaceholder('you@example.com').fill(uniqueEmail);
  await page.getByPlaceholder('••••••••').fill('Password123!');
  await page.getByRole('button', { name: 'Create Account' }).click();

  await expect(page.getByText(/Welcome back, E2E/i)).toBeVisible({ timeout: 15000 });

  // Theme toggle persistence
  await page.getByTestId('theme-toggle').click();
  await page.reload();
  const hasDarkAfterReload = await page.evaluate(() => document.documentElement.classList.contains('dark'));
  expect(hasDarkAfterReload).toBe(true);
  await page.getByTestId('theme-toggle').click();

  // 3 & 4. Trip creation + AI itinerary generation (Patna -> Muzaffarpur)
  const formInputs = page.locator('form input');
  await formInputs.nth(0).fill('Patna');
  await formInputs.nth(1).fill('Muzaffarpur');
  await page.getByRole('button', { name: 'Generate AI Itinerary' }).click();
  await expect(page.getByRole('heading', { name: 'Patna to Muzaffarpur' })).toBeVisible({ timeout: 45000 });

  // 5. Itinerary editing & deletion (Add custom activity then delete it)
  await page.getByRole('button', { name: 'Add Custom Activity' }).click();
  await page.getByPlaceholder('e.g. Louvre Museum').fill('Garib Nath Mandir');
  await page.getByRole('button', { name: /^Add$/ }).click();
  await expect(page.getByText('Garib Nath Mandir')).toBeVisible({ timeout: 15000 });
  const deleteButtons = page.getByTitle('Remove activity');
  if ((await deleteButtons.count()) > 0) {
    await deleteButtons.last().click();
  }

  // 11. PDF itinerary download
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'PDF' }).click(),
  ]);
  expect(download.suggestedFilename()).toContain('_itinerary.pdf');

  // 6. Map & Street View
  const svButtons = page.getByRole('button', { name: 'Street View' });
  if ((await svButtons.count()) > 0) {
    await svButtons.first().click();
    await expect(page.getByRole('link', { name: /Open Interactive Street View/i })).toBeVisible();
    await page.getByRole('button', { name: 'Close Street View' }).click();
  }

  await page.getByRole('button', { name: 'Map & Nearby' }).click();
  await expect(page.getByTestId('interactive-map')).toBeVisible();

  // 7 & 8. Flight search (no invalid Patna->Muzaffarpur flights) & Hotel search
  await page.getByRole('button', { name: 'Flights & Hotels' }).click();
  await expect(page.getByText(/No operational commercial passenger airport/i)).toBeVisible({ timeout: 15000 });
  await page.getByRole('button', { name: 'Real Hotel Search' }).click();
  await expect(page.getByText(/Real hotels discovered|Check price on provider/i).first()).toBeVisible({ timeout: 20000 });

  // 9. Budget calculations
  await page.getByRole('button', { name: 'Budget & Expenses' }).click();
  await expect(page.getByText('Budget Utilization')).toBeVisible();
  await page.getByPlaceholder('Dinner / Taxi / Tickets').fill('Local Auto');
  await page.getByPlaceholder('Amount').fill('20');
  await page.getByRole('button', { name: 'Add Expense' }).click();
  await expect(page.getByText('Local Auto')).toBeVisible();

  // 10. Saved places
  await page.getByRole('button', { name: 'Saved Places' }).click();
  await expect(page.getByRole('heading', { name: /Saved Places/i })).toBeVisible();

  // 12. Responsive mobile UI
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(page.getByRole('button', { name: 'Open navigation' })).toBeVisible();
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await expect(page.getByRole('button', { name: 'AI Travel Copilot' })).toBeVisible();
});
