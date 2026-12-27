import assert from 'node:assert/strict';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import {nativeTestBrowserPath, nativeTestPlaywright} from './_hmb_native_editor_fixture.mjs';

const source = process.env.HMB_SHOT_BASKET_UI_SOURCE || fileURLToPath(new URL('../../resources/editor/hmb-shot-basket.js', import.meta.url));
const browser = await nativeTestPlaywright().chromium.launch({
  headless:true,
  executablePath:nativeTestBrowserPath(),
});
try {
  const page = await browser.newPage();
  await page.setContent('<div id="basket"></div>');
  let script = fs.readFileSync(source,'utf8');
  const candidatePath = process.env.HMB_HEADER_0130_CANDIDATE;
  let prefetch = false;
  if(candidatePath){
    const bundle=fs.readFileSync(candidatePath,'utf8');
    const start=bundle.indexOf('(() => {\n  // Full approved card bounds');
    const end=bundle.indexOf('\nlet hmbQueuedBasket',start);
    if(start>=0 && end>start){
      const decor=bundle.lastIndexOf('// Local-only decoration: no workflow routing, geometry or binding changes.',start);
      script=bundle.slice(decor>=0 ? decor : start,end);
      prefetch=script.includes('prewarm:true, project_id:project');
    }
  }
  if(process.env.HMB_REQUIRE_CGT_PREPARATION==='1') assert.equal(prefetch,true,'Candidate must include CGT preparation');
  for (const [token, sheet] of [
    ['ARTWORK','launcher'],['EXTRA_ARTWORK','launcher-extra'],['HEADER_ARTWORK','header'],
    ['MINERS_ARTWORK','miners'],['DINOSTER_ARTWORK','dinoster'],
  ]) {
    const marker = `__HMB_RODONG_MART_${token}__`;
    if (script.includes(marker)) {
      const image = new URL(`../editor/hmb-rodong-mart-${sheet}.webp`, import.meta.url);
      script = script.replace(marker, 'data:image/webp;base64,' + fs.readFileSync(image,'base64'));
    }
  }
  await page.addScriptTag({content:script});
  await page.evaluate(async () => {
    const host = document.querySelector('#basket');
    const context = {ready:true, empty:true, flowName:'Art', workflowName:'Test'};
    const header = document.createElement('header');
    header.style.height = '54px';
    host.append(header);
    const art = window.__hmbRodongMartHeaderArt;
    const random = Math.random;
    const pictures = [16,17,18,20,24,26,27,28,29,32,33,34,35];
    const pool = [1,13,3,4,5,6,7,8,9,10,11,14,...pictures];
    const shades = new Set();
    const sheets = new Set();
    let previous, control;
    try {
      // The second slot now shows 13. Sweep every approved ID and skip each previous one.
      for (const id of [13, ...pictures, ...pool, 13, 16, 11, 24, 26, 14]) {
        const choices = pool.filter(value => value !== previous);
        Math.random = () => (choices.indexOf(id) + 0.5) / choices.length;
        let close;
        if (!previous || (!control && id >= 16)) close = window.__hmbMountRodongMartStartup({host,onDismiss(){},onEnter(){}});
        else if (!control) control = window.__hmbMountShotBasket({host,context,request(){}});
        else control.setContext({...context,epoch:id});
        const launcher = host.querySelector('[data-hmb-launcher-artwork]');
        const dispose = art.mount(header,art.next(),true);
        if (Number(launcher.dataset.hmbLauncherArtwork) !== id ||
            Number(header.firstElementChild?.dataset.hmbMartHeaderArtwork) !== id)
          throw Error(`Launcher/header artwork mismatch for card ${id}`);
        const photo = getComputedStyle(launcher,'::before');
        const title = launcher.querySelector('.hmb-mart-title');
        if (id >= 16) {
          const cell = (id-16)%10;
          const banner = getComputedStyle(header.firstElementChild,'::before');
          const card = launcher.getBoundingClientRect();
          if (title.textContent !== 'HMB\n로동마트' || title.scrollWidth > title.clientWidth ||
              Math.abs(title.offsetWidth - card.width * .44) > 1 || photo.clipPath !== 'none' ||
              Math.abs(parseFloat(photo.width) / parseFloat(photo.height) - 16/9) > .01 ||
              Math.abs(parseFloat(banner.width) / parseFloat(banner.height) - 16/9) > .01 ||
              launcher.dataset.hmbMartSheet !== (id<26?'2':'3') ||
              banner.backgroundImage !== photo.backgroundImage || banner.backgroundPosition !== photo.backgroundPosition)
            throw Error(`Incorrect artwork layout for card ${id}`);
          const [x,y] = photo.backgroundPosition.split(' ').map(parseFloat);
          if (Math.abs((2600-512)*x/100 - 4 - cell%5*520) > .05 ||
              Math.abs((592-288)*y/100 - 4 - Math.floor(cell/5)*296) > .05)
            throw Error(`Incorrect picture crop for card ${id}`);
          if (!sheets.has(photo.backgroundImage)) {
            sheets.add(photo.backgroundImage);
            const sheet = new Image();
            sheet.src = photo.backgroundImage.slice(5,-2);
            await sheet.decode();
            if (sheet.naturalWidth !== 2600 || sheet.naturalHeight !== 592) throw Error('Wrong picture atlas dimensions');
          }
          shades.add(getComputedStyle(title).backgroundColor);
        } else if (title.textContent !== 'HMB 로동마트' || photo.clipPath === 'none' || Number(launcher.dataset.hmbMartSheet) > 1) {
          throw Error(`Picture layout leaked into original card ${id}`);
        }
        dispose();
        close?.();
        previous = id;
      }
      if (shades.size !== pictures.length || sheets.size !== 2) throw Error('Missing distinct miner or Dinoster artwork');
      for (const [retired,replacement] of [
        [2,13],[12,11],[15,14],[19,18],[21,20],[22,18],[23,20],[25,24],[30,26],[31,27],
      ]) {
        const dispose = art.mount(header,retired-1,true);
        if (Number(header.firstElementChild?.dataset.hmbMartHeaderArtwork) !== replacement)
          throw Error(`Stale header exposed card ${retired}`);
        dispose();
      }
    } finally {
      Math.random = random;
      control?.destroy();
      header.remove();
    }
  });
  // Exercise the native header lifecycle with the real artwork implementation.
  const adapter = fs.readFileSync(new URL('../editor/hmb-rodong-editor-0130.js',import.meta.url),'utf8');
  const start = adapter.indexOf('function hmb130HeaderArtwork(');
  const end = adapter.indexOf('function hmb130ConnectionRequest(', start);
  assert.ok(start >= 0 && end > start);
  await page.addScriptTag({content:`window.testHeaderHook = (Y => {
    ${adapter.slice(start,end)}
    return hmb130HeaderArtwork;
  })({useMemo:make => make()});`});
  await page.evaluate(async () => {
    const node = document.createElement('div');
    node.dataset.nodeHeader = 'colorful';
    document.body.append(node);
    const mount = window.testHeaderHook('Fixture', 'HMB_GP_Production');
    const retire = mount(node);
    if (node.childElementCount) throw Error('Transient node decoration forced a synchronous mount');
    retire();
    await Promise.resolve();
    if (node.childElementCount) throw Error('Retired placeholder created a late decoration');

    const dispose = mount(node);
    await Promise.resolve();
    const decoration = node.firstElementChild;
    const id = decoration?.dataset.hmbMartHeaderArtwork;
    if (!id || getComputedStyle(node).position !== 'relative' || getComputedStyle(node).isolation !== 'isolate')
      throw Error('Persistent node header was not decorated before paint');
    node.replaceChildren(document.createElement('button'));
    await Promise.resolve();
    if (decoration !== node.lastElementChild || node.childElementCount !== 2)
      throw Error('In-place header refresh lost its controls or artwork');
    dispose();
    if (decoration.isConnected || getComputedStyle(node).position !== 'static')
      throw Error('Node decoration survived cleanup');

    const surface = document.createElement('header');
    surface.style.position = 'sticky';
    node.replaceWith(surface);
    const remove = mount(surface);
    if (surface.firstElementChild?.dataset.hmbMartHeaderArtwork !== id || getComputedStyle(surface).position !== 'sticky')
      throw Error('Integrated header mount changed timing, position or artwork');
    remove();
    surface.remove();
  });
  await page.evaluate(async () => {
    const host = document.querySelector('#basket');
    const context = {ready:true,empty:true,flowName:'main',workflowName:'Launcher test'};
    let reply, requests = 0;
    const control = window.__hmbMountShotBasket({host,context,request:() => {
      requests++;
      return new Promise(resolve => {reply=resolve;});
    }});
    const root = host.querySelector('[data-hmb-shot-basket]');
    const button = () => root.querySelector('.hmb-shot-basket-launcher button');
    const center = () => {
      if (!button()?.offsetWidth || root.dataset.emptyCanvas !== 'true' ||
          !button().getAttribute('aria-label').startsWith('HMB 로동마트')) throw Error('Missing empty-canvas launcher');
    };
    const absent = () => {
      if (root.querySelector('.hmb-shot-basket-launcher')) throw Error('Launcher left on a loading or populated flow');
    };
    center();
    const previous = button();
    previous.click();
    const popup = root.querySelector('dialog');
    const closed = new Promise(resolve => popup.addEventListener('close',resolve,{once:true}));
    control.setContext({...context,empty:false,hasBasket:true});
    popup.close();
    await closed;
    reply({ok:true,status:'empty',projects:[],shots:[],flow_name:'main',prepared:true});
    await new Promise(requestAnimationFrame);
    absent();
    for (const changes of [{empty:false},{ready:false},{ready:false,empty:false},
      {empty:true,hasBasket:true},{empty:false,hasBasket:true},{empty:false,workflowName:'other'}]) {
      control.setContext({...context,...changes});
      absent();
      previous.click();
      if (popup.open || requests!==1) throw Error('Detached launcher opened a stale basket');
    }
    control.setContext(context);
    center();
    control.destroy();
  });
  await page.evaluate(() => {
    window.operations = [];
    window.cgtPickerOpened = false;
    let bound = false;
    let shareRecovered = false;
    const context = {ready:true, empty:true, flowName:'Fixture flow', workflowName:'Fixture workflow'};
    const projects = [{project_id:'superwings12', name:'superwings12'}];
    const empty = {ok:true, status:'empty', projects, shots:[], flow_name:context.flowName};
    const created = {...empty, status:'ready', cgt_required:true, cgt_bound:false, nodes:{image:'Fixture ImageAsset'}};
    const shots = Array.from({length:5}, (_, index) => ({
      shot_uuid:`fixture-shot-${index+1}`, name:`e201s00${index+1}c001__`, number:index+1,
    }));
    const basket = window.__hmbMountShotBasket({
      host:document.querySelector('#basket'),
      context,
      async request(action, payload) {
        window.operations.push({action, payload});
        if(action==='status' && payload.prewarm===true) return new Promise(()=>{});
        if (action === 'create') {
          const image = document.createElement('div');
          image.className = 'react-flow__node';
          image.dataset.id = 'Fixture ImageAsset';
          image.innerHTML = '<button data-shot-add>ImageAsset Shot</button>';
          document.body.append(image);
          image.querySelector('button').addEventListener('hmb-basket-open-shot-hierarchy', event => {
            event.preventDefault();
            const picker = document.createElement('dialog');
            picker.dataset.testPicker = '';
            document.body.append(picker);
            event.detail.beforeOpen?.();
            window.previousOpen = document.querySelectorAll('dialog[open]').length;
            picker.showModal();
            window.cgtPickerOpened = true;
            window.finishCgt = committed => {
              bound = committed;
              window.cgtPickerOpened = false;
              picker.close(); picker.remove();
              return event.detail.onClose({ committed });
            };
          });
          basket.setContext({...context, empty:false});
          return created;
        }
        if (action === 'status') {
          if (!shareRecovered) {
            shareRecovered = true;
            return {...empty, status:'unavailable', projects:[], message:'공유 프로젝트 목록을 읽지 못했습니다. 읽기 권한을 확인하세요.'};
          }
          return bound ? {...created, cgt_bound:true, status:'preparing', shots}
            : document.querySelector('[data-shot-add]') ? created : empty;
        }
        throw new Error(`Unexpected action ${action}`);
      },
    });
    basket.open();
  });
  const dialog = page.getByRole('dialog', {name:'샷 바구니'});
  await dialog.getByText('공유 프로젝트 목록을 읽지 못했습니다. 읽기 권한을 확인하세요.').waitFor();
  assert.equal(await page.locator('.hmb-shot-basket-launcher:visible').count(), 0);
  const title = dialog.getByRole('heading', {name:'샷 바구니'});
  const close = dialog.getByRole('button', {name:'샷 바구니 닫기'});
  const checkTitleFocus = async () => assert.deepEqual(await title.evaluate(el =>
    [el === document.activeElement, getComputedStyle(el).outlineStyle]), [true, 'none']);
  await checkTitleFocus();
  await page.keyboard.press('Tab');
  assert.deepEqual(await close.evaluate(el =>
    [el === document.activeElement, el.matches(':focus-visible'), getComputedStyle(el).outlineStyle]), [true, true, 'solid']);
  await dialog.getByRole('button', {name:'다시 확인'}).click();
  await dialog.getByRole('combobox', {name:'프로젝트'}).selectOption('superwings12');
  await dialog.getByRole('button', {name:'샷 바구니 들기'}).click();
  await page.waitForFunction(() => window.cgtPickerOpened);
  assert.equal(await page.evaluate(() => window.previousOpen),0);
  assert.equal(await page.locator('dialog[open]').count(),1);
  assert.equal(await dialog.isVisible(),false);
  await page.evaluate(() => window.finishCgt(false));
  await dialog.waitFor({state:'visible'});
  assert.equal(await page.locator('dialog[open]').count(),1);
  await checkTitleFocus();
  await page.keyboard.press('Enter');
  await dialog.getByRole('button',{name:'CGT 샷 선택'}).click();
  await page.waitForFunction(() => window.cgtPickerOpened);
  assert.equal(await page.evaluate(() => window.previousOpen),0);
  assert.equal(await page.locator('dialog[open]').count(),1);
  await page.evaluate(() => window.finishCgt(true));
  await page.waitForFunction(()=>window.operations.at(-1).action==='status');
  await dialog.waitFor({state:'hidden',timeout:1500});
  assert.equal(await page.locator('[data-basket-view="sources"]').count(),0);
  assert.equal(await page.locator('[data-shot-add]').count(),1);
  const operations = await page.evaluate(() => window.operations);
  assert.deepEqual(operations.map(entry => entry.action), prefetch ? ['status','status','status','create','status','status'] : ['status','status','create','status','status']);
  if(prefetch){
    assert.equal(operations[2].payload.prewarm,true);
    assert.equal(operations[2].payload.project_id,'superwings12');
  }
  const creation=operations.find(entry=>entry.action==='create');
  assert.equal(creation.payload.cgt_setup,true);
  assert.equal(creation.payload.project_id,'superwings12');
  console.log('Shot Basket creates the CGT group and exits without opening or requesting media: PASS');
} finally {
  await browser.close();
}
