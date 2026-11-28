document.querySelectorAll('.place-picker').forEach(picker => {
    const input = picker.querySelector('.place-query');
    const token = picker.querySelector('input[type=hidden]');
    const results = picker.querySelector('.place-results');
    const status = picker.querySelector('.place-status');
    results.id = input.id + '-suggestions';
    input.setAttribute('aria-controls', results.id);
    let version = 0;
    let timer;

    function close() {
        results.hidden = true;
        results.replaceChildren();
    }
    function cancel() {
        clearTimeout(timer);
        close();
        return ++version;
    }
    async function search(params, active) {
        if (active !== version) return;
        status.textContent = 'Finding addresses…';
        try {
            const response = await fetch(picker.dataset.endpoint + '?' + new URLSearchParams(params));
            const data = await response.json();
            if (active !== version) return;
            if (!response.ok) throw Error(data.error);
            close();
            for (const place of data.results) {
                const button = document.createElement('button');
                button.type = 'button';
                button.textContent = place.label;
                button.addEventListener('click', () => {
                    cancel();
                    input.value = place.label;
                    token.value = place.token;
                    status.textContent = 'Location selected.';
                    input.focus();
                });
                results.append(button);
            }
            results.hidden = !results.children.length;
            status.textContent = results.hidden ? 'No matches. Try a nearby locality or PIN code.' : 'Choose an address below the search box.';
        } catch (error) {
            if (active === version) status.textContent = error.message || 'Unable to find addresses. Try again.';
        }
    }
    input.addEventListener('input', () => {
        const active = cancel();
        token.value = '';
        status.textContent = '';
        if (input.value.trim().length >= 3) {
            timer = setTimeout(() => search({q: input.value.trim()}, active), 450);
        }
    });
    picker.addEventListener('keydown', e => {
        if (e.key === 'Escape') { cancel(); input.focus(); }
    });
    document.addEventListener('pointerdown', e => {
        if (!picker.contains(e.target)) cancel();
    });
    input.addEventListener('keydown', e => {
        if (e.key === 'ArrowDown' && results.firstChild) {
            e.preventDefault();
            results.firstChild.focus();
        }
    });
    picker.querySelector('.locate-place').addEventListener('click', () => {
        const active = cancel();
        status.textContent = 'Requesting location…';
        if (!navigator.geolocation) {
            status.textContent = 'Location is unavailable. Search by locality or PIN code.';
            return;
        }
        navigator.geolocation.getCurrentPosition(
            ({coords}) => search({lat: coords.latitude.toFixed(3), lon: coords.longitude.toFixed(3)}, active),
            () => { if (active === version) status.textContent = 'Location unavailable. Enter a locality or PIN code above.'; },
            {timeout: 10000, maximumAge: 60000}
        );
    });
});
