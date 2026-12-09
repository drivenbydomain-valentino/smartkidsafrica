(function () {
  const DB_NAME = 'smartkids_cbt_offline_db';
  const DB_VERSION = 2;
  const EXAM_STORE = 'exam_packs';
  const TIMER_STORE = 'timers';
  const activeTimers = {};

  function openCBTDB() {
    return new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(EXAM_STORE)) {
          db.createObjectStore(EXAM_STORE, { keyPath: 'paper_id' });
        }
        if (!db.objectStoreNames.contains(TIMER_STORE)) {
          db.createObjectStore(TIMER_STORE, { keyPath: 'paper_id' });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }

  function localTimerKey(paperId) {
    return `sk_cbt_deadline_${Number(paperId)}`;
  }

  async function saveExamPack(pack) {
    const db = await openCBTDB();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(EXAM_STORE, 'readwrite');
      tx.objectStore(EXAM_STORE).put({
        ...pack,
        paper_id: Number(pack.paper_id),
        cachedAt: Date.now()
      });
      tx.oncomplete = () => resolve(pack);
      tx.onerror = () => reject(tx.error);
    });
  }

  async function getCachedExamPack(paperId) {
    const db = await openCBTDB();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(EXAM_STORE, 'readonly');
      const req = tx.objectStore(EXAM_STORE).get(Number(paperId));
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => reject(req.error);
    });
  }

  async function clearExamPack(paperId) {
    const id = Number(paperId);
    try {
      const db = await openCBTDB();
      await new Promise((resolve, reject) => {
        const tx = db.transaction(EXAM_STORE, 'readwrite');
        tx.objectStore(EXAM_STORE).delete(id);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
    } catch (_) {}
  }

  async function saveTimerRecord(paperId, deadlineAt) {
    const id = Number(paperId);
    try {
      localStorage.setItem(localTimerKey(id), String(deadlineAt));
    } catch (_) {}

    const db = await openCBTDB();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(TIMER_STORE, 'readwrite');
      tx.objectStore(TIMER_STORE).put({
        paper_id: id,
        deadlineAt: Number(deadlineAt),
        updatedAt: Date.now()
      });
      tx.oncomplete = () => resolve(deadlineAt);
      tx.onerror = () => reject(tx.error);
    });
  }

  async function getTimerRecord(paperId) {
    const id = Number(paperId);
    try {
      const db = await openCBTDB();
      const record = await new Promise((resolve, reject) => {
        const tx = db.transaction(TIMER_STORE, 'readonly');
        const req = tx.objectStore(TIMER_STORE).get(id);
        req.onsuccess = () => resolve(req.result || null);
        req.onerror = () => reject(req.error);
      });
      if (record && record.deadlineAt) return record.deadlineAt;
    } catch (_) {}

    try {
      const raw = localStorage.getItem(localTimerKey(id));
      if (raw) return Number(raw);
    } catch (_) {}

    return null;
  }

  async function clearTimerRecord(paperId) {
    const id = Number(paperId);
    if (activeTimers[id]) {
      clearInterval(activeTimers[id]);
      delete activeTimers[id];
    }
    try {
      localStorage.removeItem(localTimerKey(id));
    } catch (_) {}
    try {
      const db = await openCBTDB();
      await new Promise((resolve, reject) => {
        const tx = db.transaction(TIMER_STORE, 'readwrite');
        tx.objectStore(TIMER_STORE).delete(id);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
    } catch (_) {}
  }

  function getCookie(name) {
    const match = document.cookie.match(new RegExp('(?:^|;\\s*)' + name + '=([^;]+)'));
    return match ? decodeURIComponent(match[1]) : '';
  }

  async function prefetchCBTExam(paperId) {
    const packUrl = `/cbt/paper/${Number(paperId)}/offline-pack/`;
    try {
      const res = await fetch(packUrl, { credentials: 'same-origin' });
      if (res.ok) {
        const freshPack = await res.json();
        const existing = await getCachedExamPack(paperId);
        freshPack.saved_answers = {
          ...(freshPack.saved_answers || {}),
          ...((existing && existing.saved_answers) || {})
        };
        return await saveExamPack(freshPack);
      }
    } catch (_) {}
    return await getCachedExamPack(paperId);
  }

  async function selectCBTAnswer(paperId, questionId, optionKey) {
    const pack = await getCachedExamPack(paperId);
    if (!pack) return;

    pack.saved_answers = pack.saved_answers || {};
    pack.saved_answers[String(questionId)] = String(optionKey).toUpperCase();
    await saveExamPack(pack);

    const payload = new URLSearchParams({
      action: 'save',
      [`question_${questionId}`]: String(optionKey).toUpperCase()
    }).toString();
    const csrfToken = getCookie('csrftoken');

    if (navigator.onLine) {
      try {
        const res = await fetch(pack.save_url, {
          method: 'POST',
          credentials: 'same-origin',
          headers: {
            'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
            'X-CSRFToken': csrfToken
          },
          body: payload
        });
        if (res.ok) return;
      } catch (_) {}
    }

    if (window.skOfflineQueue) {
      await window.skOfflineQueue.enqueueSubmission({
        url: pack.save_url,
        method: 'POST',
        body: payload,
        csrfToken,
        label: `CBT Q${questionId}`
      });
    }
  }

  async function submitCBTExamOfflineSafe(paperId) {
    const pack = await getCachedExamPack(paperId);
    if (!pack) return;

    const params = new URLSearchParams({ action: 'submit' });
    Object.entries(pack.saved_answers || {}).forEach(([qId, opt]) => {
      if (opt) params.append(`question_${qId}`, String(opt).toUpperCase());
    });
    const body = params.toString();
    const csrfToken = getCookie('csrftoken');

    if (navigator.onLine) {
      try {
        const res = await fetch(pack.submit_url, {
          method: 'POST',
          credentials: 'same-origin',
          headers: {
            'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
            'X-CSRFToken': csrfToken
          },
          body
        });
        if (res.ok || (res.status >= 300 && res.status < 400)) {
          await clearTimerRecord(paperId);
          await clearExamPack(paperId);
          window.location.href = res.url || pack.submit_url;
          return;
        }
      } catch (_) {}
    }

    if (window.skOfflineQueue) {
      await window.skOfflineQueue.enqueueSubmission({
        url: pack.submit_url,
        method: 'POST',
        body,
        csrfToken,
        label: `Submit: ${pack.exam_title}`
      });
    }
  }

  function formatCountdown(totalSeconds) {
    const safe = Math.max(0, Math.floor(totalSeconds));
    const hrs = Math.floor(safe / 3600);
    const mins = Math.floor((safe % 3600) / 60);
    const secs = safe % 60;
    const pad = (n) => String(n).padStart(2, '0');
    return hrs > 0 ? `${pad(hrs)}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
  }

  async function startCBTTimer(paperId, options = {}) {
    const id = Number(paperId);
    if (activeTimers[id]) clearInterval(activeTimers[id]);

    const existingDeadline = await getTimerRecord(id);
    const initialSeconds =
      typeof options.remainingSeconds === 'number' && options.remainingSeconds >= 0
        ? options.remainingSeconds
        : (options.durationMinutes || 30) * 60;

    let deadlineAt = existingDeadline;
    if (!deadlineAt) {
      deadlineAt = Date.now() + initialSeconds * 1000;
      await saveTimerRecord(id, deadlineAt);
    } else if (
      navigator.onLine &&
      typeof options.remainingSeconds === 'number' &&
      options.remainingSeconds >= 0
    ) {
      const serverDeadline = Date.now() + options.remainingSeconds * 1000;
      if (Math.abs(serverDeadline - deadlineAt) > 3000) {
        deadlineAt = serverDeadline;
        await saveTimerRecord(id, deadlineAt);
      }
    }

    const tick = async () => {
      const secondsLeft = Math.max(0, Math.floor((deadlineAt - Date.now()) / 1000));
      if (typeof options.onTick === 'function') {
        options.onTick(secondsLeft, formatCountdown(secondsLeft));
      }
      if (secondsLeft <= 0) {
        clearInterval(activeTimers[id]);
        delete activeTimers[id];
        if (typeof options.onExpire === 'function') {
          await options.onExpire();
        }
      }
    };

    await tick();
    activeTimers[id] = setInterval(tick, 1000);
  }

  window.addEventListener('sk:submission-synced', function (event) {
    const url = (event.detail && event.detail.url) || '';
    const match = url.match(/\/cbt\/paper\/(\d+)\/?/);
    if (match) {
      clearTimerRecord(Number(match[1]));
      clearExamPack(Number(match[1]));
    }
  });

  window.skCBTExamOffline = {
    prefetchCBTExam,
    getCachedExamPack,
    clearExamPack,
    selectCBTAnswer,
    submitCBTExamOfflineSafe
  };

  window.skCBTTimer = {
    startCBTTimer,
    getTimerRecord,
    clearTimerRecord,
    formatCountdown
  };
})();