"""Run with Python, Pillow, numpy, Playwright and Chromium (playwright install chromium or set CHROMIUM)."""
from pathlib import Path
import os, tempfile
from PIL import Image
import numpy as np
from playwright.sync_api import sync_playwright

def preview():
    page.evaluate('() => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())))')
    return np.array(page.locator('.tile canvas').first.evaluate('c=>Array.from(c.getContext("2d").getImageData(0,0,c.width,c.height).data.filter((_,i)=>i%64<3))')).reshape(-1,3)

def check(path):
    page.goto((Path(__file__).resolve().parents[1]/'index.html').as_uri())
    with page.expect_file_chooser() as chooser:
        page.tap('#drop')
    chooser.value.set_files(path)
    page.wait_for_selector('.tile .save', timeout=5000)
    before=preview()
    assert page.locator('#stageAuto').is_visible()
    page.tap('#stageAuto')
    after=preview()
    changed=not np.array_equal(before,after)
    assert page.locator('#stageControls').is_visible() == changed
    if not changed:
        assert 'не обнаружен' in page.inner_text('#stageMessage')
    page.click('#settingsBtn')
    page.locator('.sec.closed h2').filter(has_text='Цвет').click(timeout=3000)
    page.locator('#sat').fill('30')
    richer=preview()
    if changed: assert page.input_value('#stageRange') == '100'
    assert np.ptp(richer,axis=1).mean() > np.ptp(after,axis=1).mean()
    page.locator('#sat').fill('0')
    assert np.array_equal(after,preview())
    page.click('#sheetDone')
    if changed:
        page.tap('#stageCompare')
        assert np.array_equal(before,preview())
    with page.expect_download(timeout=5000) as download:
        page.locator('.tile .save').first.click(timeout=5000)
    with Image.open(download.value.path()) as jpg:
        assert jpg.size == (1080,1350)
        rgb=np.asarray(jpg.resize((100,125)),dtype=float)
        if changed: assert np.mean(abs(rgb[:,:,2]-rgb[:,:,1])) < np.mean(abs(before[:,2]-before[:,1]))
    half=after
    if changed:
        page.tap('#stageCompare')
        assert np.array_equal(after,preview())
        page.locator('#stageRange').fill('50')
        half=preview()
        page.tap('#stageUndo')
        assert np.array_equal(before,preview())
    page.click('#settingsBtn')
    page.locator('#bright').fill('15')
    assert not np.array_equal(before,preview())
    page.click('#resetColor')
    assert np.array_equal(before,preview())
    return [np.mean(np.abs(x[:,2]-x[:,1])) for x in (before,half,after)],np.array_equal(before,after)

with sync_playwright() as engine, tempfile.TemporaryDirectory() as folder:
    browser=engine.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    page=browser.new_page(viewport={'width':390,'height':844},offline=True,is_mobile=True,has_touch=True)
    page.set_default_timeout(4000)
    errors=[]
    page.on('pageerror',lambda e: errors.append(e.name))
    for tint in [(0,0,0),(9,0,23),(0,0,75),(45,0,65),(75,0,40)]:
        path=Path(folder)/'gradient.png'
        data=np.tile(np.arange(30,180,dtype=np.uint8)[:,None,None],(1,120,3))
        data[40:55,20:100]=[170,125,95]
        Image.fromarray(data+np.uint8(tint)).resize((2400,3000)).save(path)
        values,same=check(path)
        print(tint,values,same)
        if any(tint): assert values[0]>values[1]>values[2]
        else: assert same
    assert not errors,errors
    browser.close()
