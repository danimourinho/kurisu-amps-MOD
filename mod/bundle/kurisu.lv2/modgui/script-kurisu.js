// Kurisu's face: turns the knobs, writes and takes typed values, runs the input meter,
// calibration, tap tempo, the overlays and the skins. mod-ui moves everything else.
// No dollar signs, and ES5 only: the unit's own snapshot browser is old.
function (event, funcs) {
    var root = event.icon.children().first();     // the face itself: event.icon is mod-ui's wrapper around it
    var face = event.data;
    var CALIBRATE_MS = 5000, TARGET_DB = -6, CLIP_DB = -0.3, SILENCE_DB = -59, FLOOR_DB = -36;

    function clamp(v, lo, hi) { return Math.min(hi, Math.max(lo, v)); }
    function channel() { return face.values.channel > 0.5 ? 'clean' : 'lead'; }

    function set(symbol, value) {
        funcs.set_port_value(symbol, value);     // mod-ui doesn't echo this back as a change
        show(symbol, value);
    }

    // Press handler for mouse and touch; the mouse events a browser fakes after a touch are ignored.
    function onPress(elements, action) {
        var touched = 0;
        elements.on('touchstart mousedown', function (e) {
            if (e.type === 'touchstart') touched = Date.now();
            else if (e.which !== 1 || Date.now() - touched < 1000) return;
            e.preventDefault();
            e.stopPropagation();
            action(jQuery(this));
        });
    }

    // ---- knobs and readouts ----

    function scaleOf(box) {
        return { min: +box.attr('ku-min'), max: +box.attr('ku-max'), log: !!box.attr('ku-log'), scaled: !!box.attr('ku-scaled'),
                 decimals: +box.attr('ku-decimals'), unit: box.attr('ku-unit') };
    }

    function showKnob(box, symbol, value) {
        var s = scaleOf(box);
        var at = s.log ? Math.log(value / s.min) / Math.log(s.max / s.min) : (value - s.min) / (s.max - s.min);
        var turn = 'rotate(' + (-144 + 288 * clamp(at, 0, 1)).toFixed(1) + 'deg)';
        root.find('[mod-port-symbol="' + symbol + '"] .ku-fin').css({ '-webkit-transform': turn, transform: turn });
        var text = (s.scaled ? 10 * at : value).toFixed(s.decimals);
        if (+text === 0) text = text.replace('-', '');
        box.text(text + s.unit);
    }

    function closeEditor(apply) {
        var editor = face.editor;
        if (!editor) return;
        face.editor = null;
        jQuery(document).off('.kurisu');
        var symbol = editor.box.attr('ku-value'), s = scaleOf(editor.box);
        var typed = parseFloat(editor.input.val().replace(',', '.'));
        if (apply && !isNaN(typed)) {
            if (s.scaled) typed = s.min + typed / 10 * (s.max - s.min);
            set(symbol, clamp(typed, s.min, s.max));
        } else {
            showKnob(editor.box, symbol, face.values[symbol]);
        }
    }

    function openEditor(box) {
        closeEditor(true);
        if (face.calibration) return;
        var input = jQuery('<input type="text">').val(parseFloat(box.text()));
        input.on('mousedown touchstart mousewheel click', function (e) { e.stopPropagation(); });
        input.on('keydown keypress keyup', function (e) {
            e.stopPropagation();
            if (e.type !== 'keydown') return;
            if (e.which === 13) closeEditor(true);
            if (e.which === 27) closeEditor(false);
        });
        input.on('blur', function () { closeEditor(true); });
        box.empty().append(input);
        face.editor = { box: box, input: input };
        input.focus().select();
    }

    // ---- input meter and calibration ----

    function showMeter() {
        var place = function (db) { return (clamp(db, FLOOR_DB, 0) - FLOOR_DB) / -FLOOR_DB * 90; };
        var meter = root.find('.ku-meter'), held = face.peak > -60;
        meter.toggleClass('ku-held', held);
        meter.toggleClass('ku-clip', face.peak >= CLIP_DB);
        meter.toggleClass('ku-good', face.peak >= TARGET_DB - 3 && face.peak <= TARGET_DB + 3);
        root.toggleClass('ku-loud-1', face.level > -30 && face.level <= -14).toggleClass('ku-loud-2', face.level > -14);     // the valves
        meter.find('.ku-level').css('width', place(face.level) + 'px');
        meter.find('.ku-peak').css('left', place(face.peak) - 1 + 'px');
        meter.find('b').text(held ? 'PEAK ' + face.peak.toFixed(1) + ' dB' : 'PEAK ---');
    }

    function trimText(text) { root.find('.ku-trim').text(text); }

    function showTrims() {
        root.find('.ku-trim').each(function () {
            var box = jQuery(this), symbol = box.attr('ku-value');
            showKnob(box, symbol, face.values[symbol]);
        });
        root.find('.ku-calibrate').toggleClass('ku-wanted', face.values[channel() + '_trim'] === 0);
    }

    // Lead uses the loudest peak; Clean the 95th percentile, so one hard strum doesn't decide (as the original).
    function finishCalibration(run) {
        var peaks = run.peaks.sort(function (a, b) { return a - b; });
        var loudest = peaks[peaks.length - 1];
        if (loudest >= CLIP_DB) return trimText('Clipping!');
        if (!(loudest > SILENCE_DB)) return trimText('No signal');
        var peak = run.channel === 'clean' ? peaks[Math.floor(0.95 * (peaks.length - 1))] : loudest;
        set(run.channel + '_trim', Math.round(10 * clamp(TARGET_DB - peak, -24, 24)) / 10);
    }

    function calibrate() {
        if (face.calibration) return;
        closeEditor(true);
        var run = face.calibration = { channel: channel(), peaks: [face.level], start: Date.now() };
        var tick = function () {
            var part = clamp((Date.now() - run.start) / CALIBRATE_MS, 0, 1);
            run.peaks.push(face.level);
            root.toggleClass('ku-calibrating', part < 1);
            root.find('.ku-progress i').css('width', 100 * part + '%');
            trimText('Playing ' + Math.round(100 * part) + ' %');
            if (part < 1) return;
            clearInterval(run.timer);
            face.calibration = null;
            finishCalibration(run);
        };
        tick();
        run.timer = setInterval(tick, 100);
    }

    // ---- tap tempo ----

    function tap() {
        var now = Date.now(), gap = now - (face.lastTap || 0);
        face.lastTap = now;
        if (gap >= 2000) { face.tapBpm = 0; return; }
        var bpm = 60000 / Math.max(1, gap);
        face.tapBpm = face.tapBpm ? 0.5 * (face.tapBpm + bpm) : bpm;
        if (face.values.delay_sync < 0.5) set('delay_time', Math.round(60000 / clamp(face.tapBpm, 40, 240)));
    }

    // ---- a value arrived ----

    function show(symbol, value) {
        if (symbol === 'in_level') {
            face.level = value;
            face.peak = Math.max(face.peak, value);
            if (face.calibration) face.calibration.peaks.push(value);
            return showMeter();
        }
        face.values[symbol] = value;
        if (face.editor && face.editor.box.attr('ku-value') === symbol) closeEditor(false);
        if (symbol === 'channel' || /_trim/.test(symbol)) { if (!face.calibration) showTrims(); return; }
        var box = root.find('[ku-value="' + symbol + '"]');
        if (box.length) return showKnob(box, symbol, value);
        var choices = root.find('[ku-set="' + symbol + '"]');
        if (!choices.length) return;
        choices.each(function () { jQuery(this).toggleClass('ku-selected', +this.getAttribute('ku-to') === Math.round(value)); });
        if (symbol === 'stereo') root.toggleClass('ku-stereo', value > 0.5);
        if (symbol === 'skin') root.toggleClass('ku-skin-1', Math.round(value) === 1).toggleClass('ku-skin-2', Math.round(value) === 2);
        if (symbol === 'delay_division') root.find('.ku-select span').text(choices.filter('.ku-selected').text());
    }

    function overlay(name) {
        closeEditor(true);
        root.find('.ku-list').removeClass('ku-open');
        root.find('.ku-files').hide();
        root.toggleClass('ku-show-effects', name === 'effects' && !root.hasClass('ku-show-effects'));
        root.toggleClass('ku-show-about', name === 'about' && !root.hasClass('ku-show-about'));
    }

    if (event.type === 'change' && face.values && event.symbol) show(event.symbol, event.value);
    if (event.type !== 'start') return;

    face.values = {}; face.level = face.peak = -60;
    jQuery.each(event.ports, function (i, port) { face.values[port.symbol] = port.value; });
    jQuery.each(event.ports, function (i, port) { if (port.symbol !== 'in_level') show(port.symbol, port.value); });

    onPress(root.find('[ku-value]'), openEditor);
    onPress(root.find('[ku-set]'), function (choice) {
        set(choice.attr('ku-set'), +choice.attr('ku-to'));
        root.find('.ku-list').removeClass('ku-open');
    });
    onPress(root.find('.ku-select'), function () { root.find('.ku-list').toggleClass('ku-open'); });
    onPress(root.find('.ku-calibrate'), calibrate);
    onPress(root.find('.ku-tap'), tap);
    onPress(root.find('.ku-meter'), function () { face.peak = -60; showMeter(); });
    onPress(root.find('.ku-open-effects'), function () { overlay('effects'); });
    onPress(root.find('.ku-open-about'), function () { overlay('about'); });
    onPress(root.find('.ku-close'), function () { overlay(''); });

    // The cab files: mod-ui's widget opens the list; here a press elsewhere closes it, and scrolling it doesn't zoom the pedalboard.
    root.on('mousedown touchstart', function (e) {
        if (!jQuery(e.target).closest('.ku-cab').length) root.find('.ku-files').hide();
    });
    root.find('.ku-files').on('mousewheel wheel DOMMouseScroll mousedown touchstart touchmove', function (e) { e.stopPropagation(); });
}
