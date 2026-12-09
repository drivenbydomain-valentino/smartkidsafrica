(function () {
  const DB_NAME = 'smartkids_offline_queue_db';
  const DB_VERSION = 1;
  const STORE_NAME = 'pending_submissions';

  function openQueueDB() {
    return new Promise((resolve, reject) => {
      if (!('indexedDB' in window)) {
        reject(new Error('IndexedDB not supported'));
        return;
      }
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME, { keyPath: 'id', autoIncrement: true });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }

  async function enqueueSubmission(item) {
    const db = await openQueueDB();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).add({
        url: item.url,
        method: item.method || 'POST',
        body: item.body,
        csrfToken: item.csrfToken || '',
        label: item.label || 'Submission',
        createdAt: Date.now()
      });
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  async function getAllSubmissions() {
    const db = await openQueueDB();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readonly');
      const req = tx.objectStore(STORE_NAME).getAll();
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => reject(req.error);
    });
  }

  async function deleteSubmission(id) {
    const db = await openQueueDB();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).delete(id);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  function getCsrfToken(form) {
    const input = form ? form.querySelector('input[name="csrfmiddlewaretoken"]') : null;
    if (input && input.value) return input.value;
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  function serializeForm(form, submitter) {
    const params = new URLSearchParams();
    const formData = new FormData(form);
    for (const [key, value] of formData.entries()) {
      if (typeof value === 'string') {
        params.append(key, value);
      }
    }
    if (submitter && submitter.name && !params.has(submitter.name)) {
      params.append(submitter.name, submitter.value || '');
    }
    return params.toString();
  }

  function showQueueBanner(message, tone) {
    let banner = document.getElementById('skOfflineQueueBanner');
    if (!banner) {
      banner = document.createElement('div');
      banner.id = 'skOfflineQueueBanner';
      banner.style.cssText =
        'position:fixed;bottom:64px;right:16px;z-index:1060;max-width:340px;padding:10px 14px;border-radius:10px;font-size:12px;font-weight:700;box-shadow:0 6px 18px rgba(15,23,42,0.22);border:2px solid #ffd21f;';
      document.body.appendChild(banner);
    }
    if (tone === 'synced') {
      banner.style.background = '#123c8c';
      banner.style.color = '#ffd21f';
    } else {
      banner.style.background = '#fffdf5';
      banner.style.color = '#123c8c';
    }
    banner.textContent = message;
    banner.hidden = false;
  }

  async function flushQueue() {
    if (!navigator.onLine) return;
    let items = [];
    try {
      items = await getAllSubmissions();
    } catch (_) {
      return;
    }
    if (!items.length) return;

    let syncedCount = 0;
    for (const item of items) {
      try {
        const res = await fetch(item.url, {
          method: item.method || 'POST',
          credentials: 'same-origin',
          headers: {
            'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
            'X-CSRFToken': item.csrfToken || '',
            'X-Requested-With': 'XMLHttpRequest'
          },
          body: item.body
        });
        if (res.ok || (res.status >= 300 && res.status < 400)) {
          await deleteSubmission(item.id);
          syncedCount += 1;
          window.dispatchEvent(
            new CustomEvent('sk:submission-synced', {
              detail: { url: item.url, label: item.label, body: item.body }
            })
          );
        }
      } catch (_) {
        break;
      }
    }

    if (syncedCount > 0) {
      showQueueBanner(
        `Synced ${syncedCount} queued offline item(s) with SmartKids Africa.`,
        'synced'
      );
      setTimeout(() => {
        const banner = document.getElementById('skOfflineQueueBanner');
        if (banner) banner.hidden = true;
      }, 4000);
    }
  }

  document.addEventListener('submit', async function (event) {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    if (!form.matches('[data-offline-queue="true"]')) return;

    const method = (form.getAttribute('method') || 'POST').toUpperCase();
    if (method !== 'POST') return;

    const actionUrl = form.getAttribute('action') || window.location.href;
    const serialized = serializeForm(form, event.submitter);
    const csrfToken = getCsrfToken(form);
    const label = form.getAttribute('data-queue-label') || 'Submission';

    if (!navigator.onLine) {
      event.preventDefault();
      await enqueueSubmission({
        url: actionUrl,
        method,
        body: serialized,
        csrfToken,
        label
      });
      showQueueBanner(
        `Offline: "${label}" saved locally and will submit automatically when back online.`,
        'queued'
      );
      return;
    }

    event.preventDefault();
    try {
      const response = await fetch(actionUrl, {
        method,
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
          'X-CSRFToken': csrfToken
        },
        body: serialized
      });
      if (response.redirected) {
        window.location.href = response.url;
        return;
      }
      if (response.ok) {
        window.location.reload();
        return;
      }
      form.submit();
    } catch (_) {
      await enqueueSubmission({
        url: actionUrl,
        method,
        body: serialized,
        csrfToken,
        label
      });
      showQueueBanner(
        `Connection lost: "${label}" saved locally and will sync when online.`,
        'queued'
      );
    }
  });

  window.addEventListener('online', flushQueue);
  window.addEventListener('load', flushQueue);
  window.skOfflineQueue = { enqueueSubmission, flushQueue, getAllSubmissions };
})();