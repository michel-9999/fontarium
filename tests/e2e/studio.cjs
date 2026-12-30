/** Real server and browser. Only the disposable configuration below is touched. */
const assert = require('node:assert/strict')
const { spawn } = require('node:child_process')
const fs = require('node:fs/promises')
const os = require('node:os')
const net = require('node:net')
const path = require('node:path')
const { randomUUID } = require('node:crypto')
const { once } = require('node:events')
const { setTimeout: delay } = require('node:timers/promises')
const { chromium } = require('playwright')

const root = path.resolve(__dirname, '../..')
const host = '127.0.0.1'

async function runInBrowser(browser, url, work) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 928 } })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  page.setDefaultTimeout(15000)
  const button = name => page.getByRole('button', { name, exact: true }).first()
  await page.goto(url)
  await page.locator('input[autocomplete=off]').fill(
    (await fs.readFile(path.join(work, 'config', 'setup-token'), 'utf8')).trim(),
  )
  await page.locator('input[autocomplete=username]').fill('studio-test')
  const password = randomUUID()
  for (const input of await page.locator('input[autocomplete=new-password]').all()) {
    await input.fill(password)
  }
  await button('Create owner account').click()
  await button('Workbench').waitFor()

  const api = page.context().request
  const fixtures = path.join(root, 'frontend', 'public', 'fonts')
  for (const name of ['Inter', 'Fraunces']) {
    const response = await api.post(url + '/api/v1/imports', {
      headers: { 'X-Fontarium': '1' },
      multipart: {
        files: {
          name: name + '.woff2',
          mimeType: 'font/woff2',
          buffer: await fs.readFile(path.join(fixtures, name + '.woff2')),
        },
        preview: '1', export: '1',
      },
    })
    assert.equal(response.status(), 202)
    const { id } = await response.json()
    let job
    for (let n = 0; n < 100; n++) {
      job = await (await api.get(url + '/api/v1/jobs/' + id)).json()
      if (!['running', 'queued'].includes(job.state)) break
      await delay(150)
    }
    assert.equal(job.state, 'succeeded', JSON.stringify(job.errors))
  }

  await button('Workbench').click()
  const labels = page.locator('.stage [data-layer] text')
  await labels.nth(1).waitFor()
  await button('Save preset').click()
  await page.locator('dialog').getByRole('button', { name: 'Save preset', exact: true }).click()
  await page.locator('dialog').waitFor({ state: 'hidden' })
  for (const format of ['PNG', 'live-text SVG']) {
    await button('Export').click()
    const locator = page.getByRole('button', { name: 'Download ' + format })
    await locator.waitFor()
    const [download] = await Promise.all([page.waitForEvent('download'), locator.click()])
    const file = await fs.readFile(await download.path())
    if (format === 'PNG') {
      assert.equal(file.readUInt32BE(16), 1920)
      assert.equal(file.readUInt32BE(20), 1080)
    } else {
      const text = file.toString('utf8')
      assert.doesNotMatch(text, /\/api\/v1\/|@font-face|data:font|\/static\//)
      assert.match(text, /Alpine/)
      assert.match(text, /data:image\/png/)
    }
  }

  const layout = page.getByLabel('Layout', { exact: true })
  await layout.selectOption('compare')
  await page.locator('.studio-field textarea').fill('Study')
  await page.waitForFunction(() => document.querySelectorAll('.stage [data-layer] text').length === 2)
  assert.deepEqual(await labels.allTextContents(), ['Study', 'Study'])
  await page.getByLabel('Sync text and appearance').uncheck()
  await button('Right').click()
  await page.locator('.studio-field textarea').fill('Test')
  assert.deepEqual(await labels.allTextContents(), ['Study', 'Test'])
  await layout.selectOption('pair')
  await page.locator('.stage').getByText('The first snowfall').waitFor()
  await button('First snowfall').click()
  await button('Alpine title').click()
  await page.locator('.stage').getByText('Alpine', { exact: true }).waitFor()
  await page.setViewportSize({ width: 380, height: 820 })
  assert(await page.locator('.studio').evaluate(el => el.scrollWidth <= el.clientWidth))
  await button('Browse all fonts').click()
  await page.locator('dialog').getByRole('button', { name: /Fraunces/ }).click()
  await button('Inspect Fraunces').click()
  await page.locator('.specimen-art svg[role=img]').waitFor()
  const preview = page.locator('.tester + article.paragraph-preview')
  const paragraphs = preview.locator('.paragraph-text p')
  const count = preview.getByRole('combobox', { name: 'Paragraph count' })
  const size = preview.getByRole('slider', { name: 'Paragraph size' })
  const tester = page.getByLabel('Custom preview text')
  const fontSize = el => getComputedStyle(el).fontSize
  await paragraphs.first().waitFor()
  assert.equal(await paragraphs.count(), 3)
  assert.match(await paragraphs.first().innerText(), /^Lorem ipsum/)
  assert.equal(await paragraphs.first().evaluate(fontSize), '20px')
  const initialSize = await tester.evaluate(fontSize)
  await tester.fill('Chapter one')
  for (const n of [1, 2, 3, 4, 5]) {
    await count.selectOption(String(n))
    assert.equal(await paragraphs.count(), n)
  }
  await size.press('End')
  assert.equal(await paragraphs.first().evaluate(fontSize), '36px')
  assert.equal(await tester.evaluate(fontSize), initialSize)
  assert.equal(await tester.inputValue(), 'Chapter one')
  assert(await preview.evaluate(el => el.scrollWidth <= el.clientWidth))
  assert(await page.locator('.family-page').evaluate(el => el.scrollWidth <= el.clientWidth))
  await size.press('Home')
  assert.equal(await paragraphs.first().evaluate(fontSize), '12px')
  await button('Glyphs').click()
  await page.locator('.cells button').first().waitFor()
  await page.locator('.map-grid select').selectOption({ label: 'Latin-1 Supplement' })
  await page.getByRole('button', { name: /^U\+00C0/ }).waitFor()
  await page.setViewportSize({ width: 1440, height: 928 })
  await button('Overview').click()
  await page.locator('.type-tools summary').click()
  await page.getByLabel('Feature liga', { exact: true }).selectOption('0')
  const faceStyle = el => {
    const s = getComputedStyle(el)
    return [s.fontFamily, s.fontWeight, s.fontStyle, s.fontVariationSettings, s.fontFeatureSettings]
  }
  const style = await tester.evaluate(faceStyle)
  assert.match(style.at(-1), /liga/)
  assert.deepEqual(await paragraphs.first().evaluate(faceStyle), style)
  const bodySize = await paragraphs.first().evaluate(fontSize)
  await page.getByLabel('Test size', { exact: true }).press('End')
  assert.equal(await paragraphs.first().evaluate(fontSize), bodySize)
  await button('Edit notes').click()
  await page.locator('dialog textarea').fill('A test note')
  await button('Save').click()
  await page.getByText('A test note', { exact: true }).waitFor()
  await button('Rate 4 stars').click()
  await page.locator('.rated').first().waitFor()
  for (const allow of [false, true]) {
    await button('License').click()
    await page.locator('.choice').first().click()
    await page.locator('.basis input').fill(allow ? 'Test restoration' : 'Test revocation')
    await button('Confirm permissions').click()
    await page.locator('.basis input').filter({ visible: true }).waitFor()
    await page.waitForFunction(() => document.querySelector('.basis input')?.value === '')
    await button('Overview').click()
    if (allow) await page.locator('.specimen-art svg[role=img]').waitFor()
    else await page.getByText('Preview unavailable.', { exact: false }).first().waitFor()
    assert.equal(await preview.isVisible(), allow)
  }
  assert.deepEqual(errors, [])
}

async function main() {
  const work = await fs.mkdtemp(path.join(os.tmpdir(), 'fontarium-studio-'))
  const reservation = net.createServer()
  reservation.listen(0, host)
  await once(reservation, 'listening')
  const port = reservation.address().port
  const url = 'http://' + host + ':' + port
  reservation.close()
  await once(reservation, 'close')
  const env = {
    ...process.env,
    FONTARIUM_CONFIG_DIR: path.join(work, 'config'),
    FONTARIUM_LIBRARY_DIR: path.join(work, 'library'),
    FONTARIUM_INBOX_DIR: path.join(work, 'inbox'),
    FONTARIUM_SECURE_COOKIES: 'false',
    GOOGLE_FONTS_API_KEY_FILE: '',
  }
  const server = spawn(process.env.PYTHON || 'python', [
    '-m','uvicorn','app.main:app','--no-proxy-headers','--host', host,'--port',String(port),'--log-level','warning',
  ], { cwd: root, env, stdio: 'inherit' })
  let browser
  try {
    let ready = false
    for (let i=0; i<120 && server.exitCode === null; i++) {
      ready = await fetch(url + '/readyz').then(r=>r.ok,()=>false)
      if (ready) break
      await delay(120)
    }
    assert(ready,'Server could not start. Check Python dependencies and build the frontend first.')
    browser = await chromium.launch({ executablePath: process.env.CHROMIUM_BIN || undefined, headless: true })
    await runInBrowser(browser, url, work)
    console.log('Studio browser test passed')
  } finally {
    await browser?.close()
    if (server.exitCode===null && !server.signalCode) {
      const exited = once(server, 'exit')
      server.kill('SIGTERM')
      await exited
    }
    await fs.rm(work, { recursive:true, force:true })
  }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
