document.querySelectorAll('form[data-token-url]').forEach(form => {
  let pending = false;
  const submit = form.querySelector('[type=submit]');
  const status = form.querySelector('[data-form-status]');

  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (pending) return;
    pending = true;
    submit.disabled = true;
    status.textContent = '';
    try {
      // Another tab can rotate the CSRF cookie after this form was rendered.
      const response = await fetch(form.dataset.tokenUrl, {
        mode: 'same-origin', credentials: 'same-origin', cache: 'no-store', redirect: 'error'
      });
      if (!response.ok) throw new Error();
      const {token} = await response.json();
      if (!token) throw new Error();
      form.elements.csrfmiddlewaretoken.value = token;
      HTMLFormElement.prototype.submit.call(form);
    } catch {
      pending = false;
      submit.disabled = false;
      status.textContent = 'Could not connect. Your entries are here. Try again.';
    }
  });
  window.addEventListener('pageshow', () => { pending = false; submit.disabled = false; });
});
