#!/usr/bin/env node
// Render a scene page frame by frame with Chromium, so motion is exact at any frame rate.
//
//   render.mjs <piece> cues                      write out/cues.json (sound cues, duration, captions)
//   render.mjs <piece> video [--fps 60] [--workers 4] [--safe]   write out/video.mp4 (no audio)
//   render.mjs <piece> stills t1,t2,... [--safe] [--prefix name] write out/<prefix>_<t>.png
//   render.mjs <piece> cover                     write out/cover-9x16.png from cover.html
import { createRequire } from 'module';
import { spawn } from 'child_process';
import fs from 'fs';
import path from 'path';
import os from 'os';
import { pathToFileURL } from 'url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const [, , pieceArg, mode, ...rest] = process.argv;
if (!pieceArg || !mode) { console.error('usage: render.mjs <piece> cues|video|stills|cover [...]'); process.exit(1); }
const piece = path.resolve(pieceArg);
const outDir = path.join(piece, 'out');
fs.mkdirSync(outDir, { recursive: true });
const opt = (name, def) => { const i = rest.indexOf('--' + name); return i < 0 ? def : (rest[i + 1] && !rest[i + 1].startsWith('--') ? rest[i + 1] : true); };

async function open(browser, file, query = '') {
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto(pathToFileURL(path.join(piece, file)).href + '?render=1' + query);
  try {
    await page.waitForFunction(() => window.BV && window.BV.ready, null, { timeout: 30000 });
  } catch {
    throw new Error(`${file} did not start: ${errors.join(' | ') || 'BV.start() never finished'}`);
  }
  if (errors.length) console.warn('page warnings:', errors.join(' | '));
  return page;
}

async function main() {
  const browser = await chromium.launch();
  try {
    if (mode === 'cues') {
      const page = await open(browser, 'scene.html');
      const cues = await page.evaluate(() => BV.exportCues());
      fs.writeFileSync(path.join(outDir, 'cues.json'), JSON.stringify(cues, null, 1));
      console.log(`cues: ${cues.duration.toFixed(2)}s, ${cues.sfx.length} sound effects, ${cues.captions.length} captions, music ${cues.music ? cues.music.mood : 'none'}`);
    } else if (mode === 'stills') {
      const times = String(rest[0]).split(',').map(Number);
      const prefix = opt('prefix', 'still');
      const page = await open(browser, 'scene.html', opt('safe') ? '&safe=1' : '');
      for (const t of times) {
        await page.evaluate(t => BV.seek(t), t);
        const f = path.join(outDir, `${prefix}_${t.toFixed(2).padStart(6, '0')}.png`);
        await page.screenshot({ path: f });
      }
      console.log(`stills: ${times.length} frame(s) -> out/${prefix}_*.png`);
    } else if (mode === 'cover') {
      const page = await open(browser, 'cover.html', opt('safe') ? '&safe=1' : '');
      await page.screenshot({ path: path.join(outDir, 'cover-9x16.png') });
      console.log('cover: out/cover-9x16.png');
    } else if (mode === 'video') {
      await renderVideo(browser);
    } else throw new Error('unknown mode ' + mode);
  } finally { await browser.close(); }
}

async function renderVideo(browser) {
  const fps = +opt('fps', 60);
  const safe = !!opt('safe');
  const workers = Math.max(1, +opt('workers', Math.min(4, Math.max(1, os.cpus().length - 1))));
  const probe = await open(browser, 'scene.html');
  const duration = await probe.evaluate(() => BV.duration);
  await probe.close();
  const total = Math.ceil(duration * fps);
  const per = Math.ceil(total / workers);
  const tmp = fs.mkdtempSync(path.join(outDir, '.frames-'));
  const t0 = Date.now();
  let done = 0;
  const tick = () => { done++; if (done % fps === 0 || done === total) process.stdout.write(`\rrender: ${done}/${total} frames (${((Date.now() - t0) / 1000).toFixed(0)}s)`); };

  const parts = await Promise.all([...Array(workers).keys()].map(async w => {
    const a = w * per, b = Math.min(total, a + per);
    if (a >= b) return null;
    const page = await open(browser, 'scene.html', safe ? '&safe=1' : '');
    const file = path.join(tmp, `part${w}.mp4`);
    const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'mjpeg', '-i', '-',
      '-c:v', 'libx264', '-preset', 'medium', '-crf', '12', '-pix_fmt', 'yuv420p', '-r', String(fps), file], { stdio: ['pipe', 'inherit', 'inherit'] });
    const closed = new Promise((res, rej) => ff.on('close', c => (c ? rej(new Error('ffmpeg exit ' + c)) : res())));
    for (let f = a; f < b; f++) {
      await page.evaluate(t => BV.seek(t), f / fps);
      const buf = await page.screenshot({ type: 'jpeg', quality: 96 });
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
      tick();
    }
    ff.stdin.end();
    await closed;
    await page.close();
    return file;
  }));
  process.stdout.write('\n');
  const list = path.join(tmp, 'list.txt');
  fs.writeFileSync(list, parts.filter(Boolean).map(f => `file '${f}'`).join('\n'));
  const outFile = path.join(outDir, safe ? 'video-safezone.mp4' : 'video.mp4');
  await new Promise((res, rej) => spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', outFile], { stdio: 'inherit' })
    .on('close', c => (c ? rej(new Error('concat failed')) : res())));
  fs.rmSync(tmp, { recursive: true, force: true });
  console.log(`render: ${duration.toFixed(2)}s at ${fps}fps with ${workers} worker(s) in ${((Date.now() - t0) / 1000).toFixed(0)}s -> out/${path.basename(outFile)}`);
}

main().catch(e => { console.error(e.message || e); process.exit(1); });
