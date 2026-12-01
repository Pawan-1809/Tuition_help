(() => {
  let socket, retry, delay = 1000, active = true;
  function connect() {
    if (!active || !navigator.onLine || (socket && socket.readyState < WebSocket.CLOSING)) return;
    const current = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws/inbox/');
    socket = current;
    current.onopen = () => { delay = 1000; };
    current.onmessage = event => {
      const {unread} = JSON.parse(event.data);
      if (!Number.isInteger(unread)) return;
      for (const badge of document.querySelectorAll('[data-unread]')) {
        badge.textContent = unread > 99 ? '99+' : String(unread);
        badge.hidden = unread === 0;
        badge.closest('a')?.setAttribute('aria-label', unread ? 'Inbox, ' + unread + ' unread messages' : 'Inbox');
      }
    };
    current.onclose = event => {
      if (!active || event.code === 4403) return;
      clearTimeout(retry);
      retry = setTimeout(connect, delay);
      delay = Math.min(delay * 2, 30000);
    };
  }
  window.addEventListener('pagehide', () => { active = false; clearTimeout(retry); socket?.close(); });
  window.addEventListener('pageshow', () => { active = true; connect(); });
  window.addEventListener('online', connect);
  connect();
})();
