import {expect,test} from '@playwright/test';
const id='123e4567-e89b-12d3-a456-426614174000';
test('synthetic workflow measurements remain separate from business savings',async({page})=>{
  let measurement: unknown=null;
  const row=()=>({id,status:'completed',measurement,generation_elapsed_seconds:2,net_human_seconds_saved:measurement ? 450 : null});
  await page.route('**/api/ops/care-plans',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({results:[]})}));
  await page.route('**/api/ops/measurements',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({results:[row()]})}));
  await page.route(`**/api/ops/care-plans/${id}/measurement`,route=>{
    measurement=route.request().postDataJSON();
    return route.fulfill({contentType:'application/json',body:JSON.stringify(row())});
  });
  await page.goto('/ops');
  await expect(page.getByText(/1 missing measurement records/)).toBeVisible();
  await page.getByLabel('Measurement job').selectOption(id);
  await page.getByLabel('Human baseline (seconds)').fill('600');
  await page.getByLabel('Human review (seconds)').fill('120');
  await page.getByLabel('Human correction (seconds)').fill('30');
  await page.getByLabel(/comparable scope/).check();
  await page.getByLabel('Synthetic measurements',{exact:true}).check();
  await page.getByLabel('Final review disposition').selectOption('accepted_with_corrections');
  await page.getByRole('button',{name:'Save measurement'}).click();
  await expect(page.getByText(/Measurement saved/)).toBeVisible();
  await expect(page.getByText(/1 synthetic jobs excluded/)).toBeVisible();
  await expect(page.getByText(/Net human time saved: Unknown/)).toBeVisible();
  await page.getByRole('button',{name:'Save measurement'}).click();
  await expect(page.getByText(/1 synthetic jobs excluded/)).toBeVisible();
  await page.reload();
  await expect(page.getByText(/1 synthetic jobs excluded/)).toBeVisible();
});
