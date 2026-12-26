#!/usr/bin/env python3
"""Drives the face with mod-ui's own code (headless Chrome).

    PB_TOOLS=<playbook>/tools python3 tests/test_face.py

1. Clicks every control, with the playbook's face_click_test.py, once per view (main, pedals,
   about) because each view covers the others. Every control must pass in the view it lives in.
2. Checks what only this face does: typed values, tap tempo, calibration, meter, overlays, skins.
"""
import asyncio, json, os, re, sys, tempfile
sys.path.insert(0, os.environ.get('PB_TOOLS', ''))
import face_click_test as clicks
# mod-ui puts the template inside a div.mod-pedal of its own and gives the script that div. The playbook's page
# leaves it out, so a class set on the wrong one of the two passes there and does nothing on a unit.
clicks.PAGE = clicks.PAGE.replace('%(html)s', '<div class="mod-pedal">%(html)s</div>')
from concurrent.futures import ProcessPoolExecutor
from playwright.sync_api import sync_playwright

BUNDLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'bundle', 'kurisu.lv2')
MOD_UI = clicks.mod_ui_path(None)
SEEN_TO_BELOW = ('lead_trim', 'clean_trim', 'delay_division')     # typed, or behind a list: checked in behaviour()
fails = 0


def check(name, ok, info=''):
    global fails
    fails += not ok
    print('%s %-52s %s' % ('ok  ' if ok else 'FAIL', name, info))


def view_of(symbol):
    if symbol in ('skin',):
        return 'about'
    pedal = symbol.split('_')[0] in ('boost', 'comp', 'chorus', 'delay', 'reverb')
    return 'effects' if pedal else 'clean' if symbol.startswith('clean_') else 'main'


def click_view(view, info):
    """The template with one view already open. The tool clicks only that view's controls; the
    script still starts with every port, as on a unit."""
    with tempfile.TemporaryDirectory() as d:
        page = open(info['html']).read().replace('class="mod-pedal kurisu', 'class="ku-show-%s mod-pedal kurisu' % view, 1)
        start = [{'symbol': s, 'value': p['ranges']['default']} for s, p in info['ports'].items()]
        script = 'function (event, funcs) { if (event.type === "start") event.ports = %s.concat(event.ports); return (%s)(event, funcs); }' % (json.dumps(start), open(info['js']).read())
        ports = {s: json.loads(json.dumps(p)) for s, p in info['ports'].items() if view_of(s) == view and s not in SEEN_TO_BELOW}
        if view == 'clean':
            page = page.replace('mod-port-symbol="channel"', 'mod-port-symbol="channel" class="ku-push ku-channel on"').replace('class="ku-push ku-channel" ', '')
        files = {'html': os.path.join(d, 'icon.html'), 'js': os.path.join(d, 'script.js')}
        open(files['html'], 'w').write(page)
        open(files['js'], 'w').write(script)
        return asyncio.run(clicks.run(dict(info, ports=ports, **files), MOD_UI))


def face_page(info):
    res = os.path.abspath(info['res'])
    css = open(info['css']).read().replace('{{{cns}}}', '').replace('{{{ns}}}', '')
    css = re.sub(r'url\(/resources/([^)]+)\)', lambda m: 'url(file://%s/%s)' % (res, m.group(1)), css)
    html = re.sub(r'\{\{#(.*?)\}\}.*?\{\{/\1\}\}', '', open(info['html']).read(), flags=re.S).replace('{{{cns}}}', '').replace('{{{ns}}}', '')
    return clicks.PAGE % {'modui': os.path.abspath(MOD_UI), 'css': css, 'html': html,
                          'ports': json.dumps(info['ports']), 'script': json.dumps(open(info['js']).read())}


def behaviour(info):
    with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
        path = os.path.join(d, 'face.html')
        open(path, 'w').write(face_page(info))
        browser = pw.chromium.launch()
        pg = browser.new_page(viewport={'width': 1200, 'height': 500})
        pg.goto('file://' + path)
        pg.wait_for_function('window.ready === true')
        pg.wait_for_timeout(200)
        value = lambda s: pg.evaluate('VALUES["%s"]' % s)
        read = lambda s: pg.inner_text('[ku-value="%s"]' % s)
        level = lambda db: pg.evaluate("fire({type: 'change', symbol: 'in_level', value: %g})" % db)
        fin = lambda s: pg.eval_on_selector('[mod-port-symbol="%s"] .ku-fin' % s, 'e => e.style.transform')

        pg.click('[ku-value="lead_gain"]'); pg.keyboard.type('7.3'); pg.keyboard.press('Enter')
        check('typed value sets the knob', value('lead_gain') == 7.3 and read('lead_gain') == '7.3', '%s %s' % (value('lead_gain'), fin('lead_gain')))
        pg.click('[ku-value="lead_gain"]'); pg.keyboard.type('99'); pg.keyboard.press('Escape')
        check('Escape keeps the old value', value('lead_gain') == 7.3 and read('lead_gain') == '7.3')
        pg.click('[ku-value="master"]'); pg.keyboard.type('99'); pg.click('.ku-label')
        check('typed value is clamped, a click elsewhere applies it', value('master') == 10, str(value('master')))

        before = fin('lead_low')
        pg.mouse.move(368, 320); pg.mouse.down(); pg.mouse.move(368, 280, steps=8); pg.mouse.up()
        check('dragging turns the fin', fin('lead_low') != before and value('lead_low') > 5.5, '%.2f %s' % (value('lead_low'), fin('lead_low')))

        level(-12); level(-6.2); level(-20)
        check('meter holds the peak, green near -6', pg.inner_text('.ku-meter b') == 'PEAK -6.2 dB' and 'ku-good' in pg.get_attribute('.ku-meter', 'class'))
        glow = lambda: float(pg.eval_on_selector('.ku-hot', "e => { e.style.transition = 'none'; return getComputedStyle(e).opacity; }"))
        steps = [(level(db), glow())[1] for db in (-60, -20, -5)]
        pg.eval_on_selector('.ku-power', "e => e.classList.add('on')")
        check('valves glow, brighter as you play, dark with POWER off', steps == [.6, .8, 1] and glow() == 0, '%s, off %g' % (steps, glow()))
        pg.eval_on_selector('.ku-power', "e => e.classList.remove('on')")
        pg.evaluate("jQuery('.ku-files').show()"); pg.mouse.click(700, 90)
        check('a press elsewhere closes the cab file list', not pg.is_visible('.ku-files'))
        level(0.5)
        check('meter turns red on a clip', 'ku-clip' in pg.get_attribute('.ku-meter', 'class'))
        pg.click('.ku-meter')
        check('a click resets the peak', pg.inner_text('.ku-meter b') == 'PEAK ---')

        level(-30); pg.click('.ku-calibrate'); level(-15.4); level(-25)
        pg.wait_for_timeout(1000)
        playing = pg.inner_text('.ku-trim.ku-for-lead')
        pg.wait_for_timeout(4600)
        check('calibration puts the loudest peak at -6 dB', value('lead_trim') == 9.4 and value('clean_trim') == 0, '%s, then %s' % (playing, read('lead_trim')))
        check('Calibrate is no longer highlighted', 'ku-wanted' not in pg.get_attribute('.ku-calibrate', 'class'))
        level(-60); pg.click('.ku-calibrate'); pg.wait_for_timeout(5400)
        check('silence leaves the trim alone', value('lead_trim') == 9.4 and pg.inner_text('.ku-trim.ku-for-lead') == 'No signal')
        pg.click('[mod-port-symbol="channel"]')
        check('Clean shows its own knobs and asks for calibration', pg.is_visible('[ku-value="clean_gain"]') and not pg.is_visible('[ku-value="lead_gain"]')
              and 'ku-wanted' in pg.get_attribute('.ku-calibrate', 'class'))

        pg.click('.ku-open-effects')
        for _ in range(4):
            pg.click('.ku-tap'); pg.wait_for_timeout(480)
        check('tap tempo sets the delay time', 460 < value('delay_time') < 640, '%g ms' % value('delay_time'))
        picked = []
        for i in (4, 3, 1, 0, 2):
            pg.click('.ku-select'); pg.click('.ku-list [ku-to="%d"]' % i)
            picked.append(value('delay_division'))
        check('division list picks each value', picked == [4, 3, 1, 0, 2] and pg.inner_text('.ku-select') == '1/8.' and not pg.is_visible('.ku-list'))
        pg.click('[ku-value="boost_level"]'); pg.keyboard.type('5'); pg.keyboard.press('Enter')
        check('Boost Level is typed 0-10, stored in dB', value('boost_level') == 3 and read('boost_level') == '5.0', '%g dB' % value('boost_level'))
        pg.click('.ku-open-about')
        check('About replaces Effects', pg.is_visible('.ku-about') and pg.evaluate("getComputedStyle(root.find('.ku-effects')[0]).visibility") == 'hidden')
        pg.click('[ku-set="skin"][ku-to="2"]'); pg.click('.ku-about .ku-close')
        check('skin changes the plate', 'plate-2' in pg.eval_on_selector('.ku-plate', 'e => getComputedStyle(e).backgroundImage'))
        check('no script errors', pg.evaluate('errors') == [], str(pg.evaluate('errors')))
        browser.close()


def main():
    info = clicks.load_bundle(BUNDLE)
    text = open(info['js']).read()
    check('script has no dollar sign', '$' not in text)
    views = ('main', 'clean', 'effects', 'about')
    with ProcessPoolExecutor(2) as pool:
        results = list(pool.map(click_view, views, [info] * len(views)))
    for view, (bad, notes) in zip(views, results):
        for line in bad:
            print('    ' + line)
        missing = [n for n in notes if 'not on the face' in n]
        check('clicks: %s view' % view, not bad and not missing, '%d controls%s' % (len(notes), ' '.join(missing)))
    behaviour(info)
    print('%d failure(s)' % fails)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
