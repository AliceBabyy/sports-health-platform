/* 身材/围度弹窗接入刻度尺；沿用 body.js 的原表单、编辑状态、字段名和提交接口。 */
(function () {
  const gender = window.BODY_USER_GENDER || '';
  const defaultHeight = gender === '男' ? 175 : (gender === '女' ? 160 : 170);
  const defaultWeight = gender === '男' ? 75 : (gender === '女' ? 60 : 70);
  const lengthFields = {
    height: { min: 50, max: 250, initial: defaultHeight, unit: 'cm' },
    arm: { min: 10, max: 100, initial: 30, unit: 'cm' },
    chest: { min: 30, max: 200, initial: 90, unit: 'cm' },
    waist: { min: 30, max: 200, initial: 75, unit: 'cm' },
    hip: { min: 40, max: 200, initial: 95, unit: 'cm' },
    thigh: { min: 20, max: 150, initial: 55, unit: 'cm' },
    calf: { min: 15, max: 100, initial: 35, unit: 'cm' },
  };
  Object.keys(lengthFields).forEach(function (key) {
    lengthFields['target_' + key] = Object.assign({}, lengthFields[key]);
  });
  lengthFields.height.autoDefault = defaultHeight;
  const weightConfig = { min: 20, max: 250, initial: defaultWeight, unit: 'kg', autoDefault: defaultWeight };
  const configs = Object.assign({}, lengthFields, {
    weight: weightConfig,
    target_weight: Object.assign({}, weightConfig),
    body_fat: { min: 1, max: 70, initial: 20, unit: '%' },
    target_body_fat: { min: 1, max: 70, initial: 20, unit: '%' },
  });

  function latestPlaceholder(input) {
    const match = String(input.placeholder || '').match(/沿用\s+(-?\d+(?:\.\d+)?)/);
    return match ? parseFloat(match[1]) : null;
  }

  function enhance(mask) {
    if (!window.MobileRuler || !mask.classList.contains('open')) return;
    const editing = (mask.querySelector('.modal-title') || {}).textContent?.indexOf('编辑') === 0;
    mask.querySelectorAll('form input[type="number"][name]').forEach(function (input) {
      const base = configs[input.name];
      if (!base) return;
      const item = input.closest('.form-item');
      if (item) item.classList.add('ruler-form-item');
      const label = item ? item.querySelector('.field-label') : null;
      if (label && !input.getAttribute('aria-label')) input.setAttribute('aria-label', label.textContent.trim());
      const ruler = window.MobileRuler.attach(input, Object.assign({ step: 0.1, major: 1 }, base));
      if (!editing && input.value.trim() === '') {
        const latest = latestPlaceholder(input);
        if (latest != null && Number.isFinite(latest)) ruler.setDefault(latest);
        else if (base.autoDefault != null) ruler.setDefault(base.autoDefault);
      }
      ruler.sync();
      requestAnimationFrame(ruler.draw);
    });
  }

  new MutationObserver(function (records) {
    records.forEach(function (record) {
      if (record.type === 'attributes' && record.target.classList.contains('modal-mask')) enhance(record.target);
    });
  }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ['class'] });
})();
