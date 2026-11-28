async function getDevicePosition() {
    if (!window.isSecureContext || !navigator.geolocation) {
        throw Error('Device location requires HTTPS and a supported browser.');
    }
    const locate = (enableHighAccuracy, timeout, maximumAge) => new Promise((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(resolve, reject, {enableHighAccuracy, timeout, maximumAge});
    });
    try {
        return await locate(true, 8000, 60000);
    } catch (error) {
        if (error.code === 1) throw Error('Allow location access in your browser to use GPS.');
        try {
            return await locate(false, 9000, 120000);
        } catch (retryError) {
            throw Error(retryError.code === 1 ? 'Location permission was denied.' : 'Your device could not get a location.');
        }
    }
}

document.querySelectorAll('.place-picker').forEach(picker => {
    const input = picker.querySelector('.place-query');
    const token = picker.querySelector('input[type=hidden]');
    const results = picker.querySelector('.place-results');
    const status = picker.querySelector('.place-status');
    const locateBtn = picker.querySelector('.locate-place');
    results.id = input.id + '-suggestions';
    input.setAttribute('aria-controls', results.id);
    let version = 0;
    let timer;
    let pending;

    function close() {
        results.hidden = true;
        results.replaceChildren();
    }
    function cancel() {
        clearTimeout(timer);
        pending?.abort();
        locateBtn.disabled = false;
        close();
        return ++version;
    }
    function selectPlace(place, message = '✓ Location selected.') {
        cancel();
        input.value = place.label;
        token.value = place.token;
        status.textContent = message;
    }
    async function search(params, active, device = false) {
        if (active !== version) return;
        status.textContent = 'Finding addresses…';
        try {
            pending = new AbortController();
            const response = await fetch(picker.dataset.endpoint + '?' + new URLSearchParams(params), {signal: pending.signal});
            const data = await response.json();
            if (active !== version) return;
            if (!response.ok) throw Error(data.error || 'Unable to find addresses.');
            close();
            const list = data.results || [];
            for (const place of list) {
                const button = document.createElement('button');
                button.type = 'button';
                button.textContent = place.label;
                button.addEventListener('click', () => {
                    selectPlace(place);
                    input.focus();
                });
                results.append(button);
            }
            results.hidden = !results.children.length;
            if (results.hidden) {
                status.textContent = 'No matches. Try a nearby locality, city or PIN code.';
            } else if (device) {
                status.textContent = 'Location found. Select the address or GPS pin to confirm.';
            } else {
                status.textContent = `Showing ${list.length} address suggestion${list.length > 1 ? 's' : ''} — select one or add your locality and PIN to narrow the list.`;
            }
        } catch (error) {
            if (active === version) status.textContent = error.message || 'Unable to find addresses. Try again.';
        } finally {
            if (active === version) locateBtn.disabled = false;
        }
    }

    input.addEventListener('input', () => {
        const active = cancel();
        token.value = '';
        status.textContent = '';
        const q = input.value.trim();
        if (q.length >= 2) {
            timer = setTimeout(() => search({q}, active), 380);
        }
    });
    input.addEventListener('focus', () => {
        const q = input.value.trim();
        if (!token.value && q.length >= 2 && results.hidden) {
            const active = ++version;
            timer = setTimeout(() => search({q}, active), 150);
        }
    });
    picker.addEventListener('keydown', e => {
        if (e.key === 'Escape') {
            cancel();
            input.focus();
            return;
        }
        const buttons = Array.from(results.querySelectorAll('button'));
        if (!buttons.length) return;
        const idx = buttons.indexOf(document.activeElement);
        if (e.key === 'ArrowDown') {
            e.preventDefault();
            buttons[idx < buttons.length - 1 ? idx + 1 : 0].focus();
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            if (idx > 0) buttons[idx - 1].focus();
            else input.focus();
        }
    });
    document.addEventListener('pointerdown', e => {
        if (!picker.contains(e.target)) {
            cancel();
            if (!token.value) status.textContent = '';
        }
    });

    if (locateBtn) {
        locateBtn.addEventListener('click', async () => {
            const active = cancel();
            locateBtn.disabled = true;
            status.textContent = 'Detecting your current location…';

            try {
                const {coords} = await getDevicePosition();
                if (active === version) {
                    await search({lat: coords.latitude.toFixed(5), lon: coords.longitude.toFixed(5)}, active, true);
                }
            } catch (error) {
                if (active === version) status.textContent = error.message + ' Search by locality or PIN instead.';
            } finally {
                if (active === version) locateBtn.disabled = false;
            }
        });
    }
});
