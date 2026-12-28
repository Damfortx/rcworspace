// Ejecutar con Playwright instalado y el servidor de Mech3D activo.
import { chromium } from 'playwright';
import assert from 'node:assert/strict';

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH || undefined,
  args: ['--enable-unsafe-swiftshader'],
});
try {
  const page = await browser.newPage({viewport:{width:1280,height:720}});
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(process.env.PLANE_URL || 'http://localhost:8000/avion');
  const panel = page.locator('.part-tools');
  for (const mode of ['print3d','foamboard']) {
    await page.click('[data-fab="' + mode + '"]');
    if (mode === 'foamboard') await page.locator('.overview').getByText(/elementos/).waitFor();
    await page.fill('#assembly input','ala');
    const row = page.locator('.parts>div:visible').first();
    await page.waitForFunction(() => [...document.querySelectorAll('.parts canvas')].some(c =>
      c.getContext('2d').getImageData(0,0,c.width,c.height).data.some(n=>n>0)));
    await row.locator('.eye').click();
    await row.locator('[aria-label="Mostrar pieza"]').click();
    await row.locator('[aria-label="Ocultar pieza"]').waitFor();
    await row.locator('.part').click();
    await panel.locator('.primary').click();
    assert.ok(await panel.locator('[name=z]').evaluate(el=>el.valueAsNumber>0));
    await panel.getByText('Explorar',{exact:true}).click();
    await page.locator('#view.isolated').waitFor();
    await panel.getByText('Restaurar',{exact:true}).click();
    assert.equal(await panel.isVisible(),false);
    await page.click('#stage');
    assert.equal((await page.locator('#view').boundingBox()).width,1280);
    await page.click('#stage');
    await page.click('#inspect-tabs button:last-child');
    assert.ok(await page.locator('#stats').isVisible());
    await page.click('#inspect-tabs button:first-child');
  }
  assert.deepEqual(errors,[]);
} finally {
  await browser.close();
}
