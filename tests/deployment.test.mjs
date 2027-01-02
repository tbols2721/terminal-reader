import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { execFileSync } from 'node:child_process';
import { mkdtemp, readFile, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const version = JSON.parse(await readFile(path.join(root, 'manifest.json'))).version;
const zip = path.join(root, `terminal-reader-v${version}.zip`);

test('clean repository and release ZIP load without a build; reload preserves identity and local settings', {timeout: 90000}, async t => {
  const temp = await mkdtemp(path.join(tmpdir(), 'terminal-deploy-'));
  t.after(() => rm(temp, {recursive:true, force:true}));
  const source = path.join(temp, 'checkout');
  const release = path.join(temp, 'release');
  execFileSync('git', ['clone', '--quiet', '--local', '--no-hardlinks', root, source]);
  execFileSync('unzip', ['-q', zip, '-d', release]);
  for (const [name, extension] of [['checkout', source], ['release archive', release]]) {
    await t.test(name, async () => {
      const profile = path.join(temp, name === 'checkout' ? 'source-profile' : 'release-profile');
      const manifestPath = path.join(extension, 'manifest.json');
      const currentManifest = await readFile(manifestPath, 'utf8');
      // Simulate the previous manifest version on this disposable same-path checkout.
      const previous = JSON.parse(currentManifest);
      previous.version = '0.0.1';
      await writeFile(manifestPath, JSON.stringify(previous));
      const context = await chromium.launchPersistentContext(profile, {
        channel:'chromium', headless:true,
        executablePath:process.env.CHROMIUM_EXECUTABLE || undefined,
        args:[`--disable-extensions-except=${extension}`, `--load-extension=${extension}`],
      });
      try {
        const worker = context.serviceWorkers()[0] || await context.waitForEvent('serviceworker');
        const id = new URL(worker.url()).host;
        assert.equal(await worker.evaluate(() => chrome.runtime.getManifest().version), '0.0.1');
        await worker.evaluate(() => chrome.storage.local.set({settings:{size:23,font:'serif'}}));
        // Replace only the old manifest with the real committed version at the same path.
        await writeFile(manifestPath, currentManifest);
        const management = await context.newPage();
        await management.goto('chrome://extensions');
        const dev = management.locator('#devMode');
        if (await dev.getAttribute('aria-pressed') !== 'true' && await dev.getAttribute('aria-checked') !== 'true') await dev.click();
        const item = management.locator('extensions-item').filter({hasText:'Terminal Reader'});
        await item.locator('#dev-reload-button').click();
        const page = await context.newPage();
        let found;
        for (let i=0; i<80 && !found; i++) {
          try {
            await page.goto(`chrome-extension://${id}/reader.html`, {timeout:3000});
            const state = await page.evaluate(async () => ({id:chrome.runtime.id, version:chrome.runtime.getManifest().version, settings:(await chrome.storage.local.get('settings')).settings}));
            if (state.version === version) found=state;
          } catch {}
          if (!found) await new Promise(r=>setTimeout(r,100));
        }
        assert.deepEqual(found, {id,version,settings:{size:23,font:'serif'}});
        await page.locator('#message').waitFor({state:'visible'});
        const history = JSON.parse(await readFile(path.join(extension,'changelog.json')));
        await context.setOffline(true);
        const opened = context.waitForEvent('page');
        await page.locator('#history').press('Enter');
        const notes = await opened;
        await notes.waitForLoadState('domcontentloaded');
        assert.equal(notes.url(), `chrome-extension://${id}/changelog.html`);
        assert.equal(await notes.locator('h1').innerText(), "What's new");
        assert.equal(await notes.locator('section').count(), history.releases.length);
        for (const row of history.releases) {
          const section = notes.locator(`section[data-version="${row.version}"]`);
          assert.equal(await section.locator('time').innerText(),row.date);
          assert.deepEqual(await section.locator('li').allTextContents(),row.changes);
        }
        assert.equal(await notes.locator('script').count(),0);
        await notes.setViewportSize({width:320,height:568});
        await notes.locator('html').evaluate(e => { e.style.setProperty('--font-size','38px'); e.style.fontSize='200%'; });
        assert.equal(await notes.locator('main').evaluate(e=>getComputedStyle(e).fontSize),'38px');
        assert.ok(await notes.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        await notes.close();
        await context.setOffline(false);
        assert.deepEqual(await page.evaluate(async () => (await chrome.storage.local.get('settings')).settings),found.settings);

      } finally { await context.close(); }
    });
  }
});
