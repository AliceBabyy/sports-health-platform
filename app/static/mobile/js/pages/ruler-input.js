/* 手机端轻量横向刻度尺：Canvas 只绘制可见刻度，支持触控/点选/键盘，值与原 number input 双向同步。 */
(function () {
  const instances = new WeakMap();

  function clamp(value, min, max) { return Math.min(max, Math.max(min, value)); }

  function attach(input, options) {
    if (!input) return null;
    if (instances.has(input)) return instances.get(input);
    const config = Object.assign({ min: 0, max: 200, step: 0.1, major: 1, initial: 60, unit: '' }, options || {});
    const canvas = document.createElement('canvas');
    canvas.className = 'ruler-canvas';
    canvas.tabIndex = 0;
    canvas.setAttribute('role', 'slider');
    canvas.setAttribute('aria-label', (input.getAttribute('aria-label') || input.name || '数值') + '刻度尺');
    canvas.setAttribute('aria-valuemin', String(config.min));
    canvas.setAttribute('aria-valuemax', String(config.max));
    input.inputMode = 'decimal';
    input.insertAdjacentElement('afterend', canvas);
    const context = canvas.getContext('2d');
    let value = Number.isFinite(parseFloat(input.value)) ? parseFloat(input.value) : config.initial;
    let width = 0;
    let height = 76;
    const pixelsPerStep = 5;

    function snap(raw) {
      const steps = Math.round((clamp(raw, config.min, config.max) - config.min) / config.step);
      return +(config.min + steps * config.step).toFixed(1);
    }

    function updateAria(hasValue) {
      canvas.setAttribute('aria-valuenow', value.toFixed(1));
      canvas.setAttribute('aria-valuetext', hasValue === false ? '未填写' : value.toFixed(1) + (config.unit ? ' ' + config.unit : ''));
    }

    function draw() {
      const rect = canvas.getBoundingClientRect();
      width = Math.max(1, rect.width);
      height = Math.max(76, rect.height || 76);
      const ratio = Math.min(2, window.devicePixelRatio || 1);
      const pixelWidth = Math.round(width * ratio);
      const pixelHeight = Math.round(height * ratio);
      if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
        canvas.width = pixelWidth;
        canvas.height = pixelHeight;
      }
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, width, height);
      const center = width / 2;
      const visibleSteps = Math.ceil(center / pixelsPerStep) + 2;
      const centerIndex = Math.round((value - config.min) / config.step);
      const majorEvery = Math.max(1, Math.round(config.major / config.step));
      const labelEvery = majorEvery * 5;
      context.lineCap = 'round';
      context.textAlign = 'center';
      context.textBaseline = 'top';
      context.font = '11px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif';
      for (let index = centerIndex - visibleSteps; index <= centerIndex + visibleSteps; index++) {
        const raw = config.min + index * config.step;
        if (raw < config.min - config.step || raw > config.max + config.step) continue;
        const tickValue = snap(raw);
        const x = center + (tickValue - value) / config.step * pixelsPerStep;
        const major = index % majorEvery === 0;
        const middle = index % Math.max(1, Math.round(majorEvery / 2)) === 0;
        const tickHeight = major ? 18 : (middle ? 13 : 8);
        context.strokeStyle = major ? '#929292' : '#cecece';
        context.lineWidth = major ? 1.15 : 1;
        context.beginPath();
        context.moveTo(x, 26 - tickHeight / 2);
        context.lineTo(x, 26 + tickHeight / 2);
        context.stroke();
        if (index % labelEvery === 0) {
          context.fillStyle = '#888888';
          context.fillText(String(Math.round(tickValue)), x, 43);
        }
      }
      context.strokeStyle = '#35b789';
      context.lineWidth = 1.6;
      context.beginPath();
      context.moveTo(center, 8);
      context.lineTo(center, 57);
      context.stroke();
      context.fillStyle = '#35b789';
      context.beginPath();
      context.moveTo(center - 4, 5);
      context.lineTo(center + 4, 5);
      context.lineTo(center, 11);
      context.closePath();
      context.fill();
      updateAria(Number.isFinite(parseFloat(input.value)));
    }

    function commit(raw) {
      value = snap(raw);
      input.value = value.toFixed(1);
      input.dispatchEvent(new Event('input', { bubbles: true }));
      input.dispatchEvent(new Event('change', { bubbles: true }));
      draw();
    }

    function sync() {
      const parsed = parseFloat(input.value);
      if (Number.isFinite(parsed)) value = snap(parsed);
      draw();
    }

    function setDefault(raw) {
      value = snap(raw);
      input.value = value.toFixed(1);
      draw();
    }

    let drag = null;
    canvas.addEventListener('pointerdown', function (event) {
      if (event.button != null && event.button !== 0) return;
      event.preventDefault();
      canvas.setPointerCapture(event.pointerId);
      drag = { id: event.pointerId, x: event.clientX, start: value, moved: false };
    });
    canvas.addEventListener('pointermove', function (event) {
      if (!drag || drag.id !== event.pointerId) return;
      const delta = event.clientX - drag.x;
      if (Math.abs(delta) > 3) drag.moved = true;
      if (!drag.moved) return;
      event.preventDefault();
      commit(drag.start - delta / pixelsPerStep * config.step);
    });
    function finish(event) {
      if (!drag || drag.id !== event.pointerId) return;
      if (!drag.moved) {
        const rect = canvas.getBoundingClientRect();
        commit(value + (event.clientX - rect.left - rect.width / 2) / pixelsPerStep * config.step);
      }
      drag = null;
    }
    canvas.addEventListener('pointerup', finish);
    canvas.addEventListener('pointercancel', function () { drag = null; });
    canvas.addEventListener('keydown', function (event) {
      let next = value;
      if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') next -= config.step;
      else if (event.key === 'ArrowRight' || event.key === 'ArrowUp') next += config.step;
      else if (event.key === 'PageDown') next -= config.major;
      else if (event.key === 'PageUp') next += config.major;
      else if (event.key === 'Home') next = config.min;
      else if (event.key === 'End') next = config.max;
      else return;
      event.preventDefault();
      commit(next);
    });
    input.addEventListener('input', sync);
    input.addEventListener('change', sync);
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    const api = { sync, setDefault, draw, canvas, input };
    instances.set(input, api);
    sync();
    return api;
  }

  window.MobileRuler = { attach };
})();
