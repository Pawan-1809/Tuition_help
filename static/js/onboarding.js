(() => {
  const shell = document.querySelector('.flow-shell');
  if (!shell) return;
  let saving = false;
  const panel = () => shell.querySelector('#onboarding-panel');
  const key = () => 'tuition.draft.' + panel().dataset.user + '.' + panel().dataset.stage;
  const controls = form => [...form.elements].filter(el => el.name && el.name !== 'csrfmiddlewaretoken');

  function formDefinition(container) {
    const copy = container.querySelector('form').cloneNode(true);
    copy.elements.csrfmiddlewaretoken?.remove();
    return copy.innerHTML;
  }

  function releaseSelects(container) {
    if (window.jQuery?.fn.select2) {
      jQuery(container).find('select.select2-hidden-accessible').select2('destroy');
      document.documentElement.classList.toggle('dropdown-open', Boolean(document.querySelector('.select2-dropdown')));
    }
  }

  function draft(form, restore = false) {
    try {
      const values = restore ? JSON.parse(sessionStorage.getItem(key()) || '{}') : {};
      for (const el of controls(form)) {
        if (restore && (!(el.name in values) || el.disabled)) continue;
        if (el.type === 'radio') {
          if (restore) el.checked = values[el.name] === el.value;
          else if (el.checked) values[el.name] = el.value;
        } else if (el.type === 'checkbox') {
          if (restore) el.checked = values[el.name]; else values[el.name] = el.checked;
        } else if (el.multiple) {
          if (restore) {
            for (const value of values[el.name]) {
              if (![...el.options].some(o => o.value === value) && el.dataset.tags) el.add(new Option(value, value));
            }
            for (const option of el.options) option.selected = values[el.name].includes(option.value);
          } else values[el.name] = [...el.selectedOptions].map(o => o.value);
        } else if (restore) el.value = values[el.name]; else values[el.name] = el.value;
      }
      if (!restore) sessionStorage.setItem(key(), JSON.stringify(values));
    } catch { /* The server still saves each completed step when browser storage is unavailable. */ }
  }

  function activate(restore, initial = false) {
    const form = panel().querySelector('form');
    if (restore) draft(form, true);
    if (!initial) {
      panel().querySelectorAll('.contact-pair').forEach(initContactPair);
      initSelects(panel());
    } else {
      form.elements.same_as_phone?.dispatchEvent(new Event('change', {bubbles:true}));
    }
    function toggleLocation() {
      if (!form.elements.setting) return;
      const setting = form.elements.setting.value;
      for (const [name, show] of [['city', setting === 'home' || setting === 'coaching'], ['coaching_address_line', setting === 'coaching']]) {
        const field = form.elements[name];
        field.closest('.form-group').hidden = !show;
        field.disabled = !show;
        field.required = show;
      }
    }
    toggleLocation();
    form.addEventListener('change', () => { toggleLocation(); draft(form); });
    form.addEventListener('input', () => draft(form));
    if (window.jQuery) jQuery(form).on('select2:select select2:unselect', () => draft(form));
  }

  async function navigate(url, form) {
    if (saving) return;
    saving = true;
    const old = panel();
    const button = old.querySelector('[type=submit]');
    const oldKey = key();
    const preview = form && form.elements.setting?.value !== 'parent'
      ? old.querySelector('template[data-flow-preview]')?.content.firstElementChild.cloneNode(true) : null;
    const previewDefinition = preview && formDefinition(preview);
    button.disabled = true;
    old.setAttribute('aria-busy','true');
    old.querySelector('.flow-status').textContent = form ? 'Saving…' : 'Loading…';
    if (preview) {
      old.replaceWith(preview);
      activate(true);
      preview.querySelector('[type=submit]').disabled = true;
      preview.querySelector('h1').focus();
    }
    try {
      const response = await fetch(url, {method: form ? 'POST' : 'GET', body: form ? new FormData(form) : undefined,
                                        headers: {'X-Onboarding':'panel'}});
      if (!response.ok) throw Error('Unable to save');
      if (response.headers.get('Content-Type')?.includes('application/json')) {
        const {redirect} = await response.json();
        try { sessionStorage.removeItem(oldKey); } catch {}
        location.assign(redirect);
        return;
      }
      const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
      const next = doc.getElementById('onboarding-panel');
      if (form && (response.redirected || !next?.querySelector('.errorlist'))) {
        try { sessionStorage.removeItem(oldKey); } catch {}
      }
      if (!next) { location.assign(response.url); return; }
      if (next.dataset.url !== location.pathname) history.pushState({}, '', next.dataset.url);
      document.title = next.querySelector('h1').textContent + ' | Tuition Connect';
      if (preview?.dataset.stage === next.dataset.stage && previewDefinition === formDefinition(next)) {
        // The user may already be typing or browsing a dropdown on this screen.
        const currentForm = preview.querySelector('form');
        currentForm.elements.csrfmiddlewaretoken.value = next.querySelector('form').elements.csrfmiddlewaretoken.value;
        currentForm.querySelector('[type=submit]').disabled = false;
        preview.querySelector('template[data-flow-preview]')?.remove();
        const following = next.querySelector('template[data-flow-preview]');
        if (following) preview.append(following);
        releaseSelects(old);
        return;
      }
      if (preview && preview.dataset.stage === next.dataset.stage) draft(preview.querySelector('form'));
      releaseSelects(old);
      if (preview) releaseSelects(preview);
      (preview || old).replaceWith(next);
      activate(!next.querySelector('.errorlist'));
      next.querySelector('.errorlist')?.closest('.form-group')?.querySelector('input,select,textarea')?.focus();
      if (!next.querySelector('.errorlist')) next.querySelector('h1').focus();
    } catch {
      if (preview) {
        releaseSelects(preview);
        preview.replaceWith(old);
      }
      old.querySelector('.flow-status').textContent = 'Could not confirm the save. Your entry is here. Try again.';
    } finally { saving = false; button.disabled = false; old.removeAttribute('aria-busy'); }
  }
  shell.addEventListener('submit', e => {
    if (!e.target.matches('#onboarding-form')) return;
    e.preventDefault(); navigate(e.target.action, e.target);
  });
  shell.addEventListener('click', e => {
    const back = e.target.closest('[data-flow-back]');
    if (back) { e.preventDefault(); navigate(back.href); }
  });
  window.addEventListener('popstate', () => location.reload());
  activate(!panel().querySelector('.errorlist'), true);
})();
