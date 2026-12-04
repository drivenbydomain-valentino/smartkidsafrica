(function () {
    const DB_NAME = "smartkids_cbt_offline";
    const DB_VERSION = 1;
    const STORE_ATTEMPTS = "pending_submissions";
    const STORE_DRAFTS = "draft_answers";

    function openDB() {
        return new Promise((resolve, reject) => {
            const req = indexedDB.open(DB_NAME, DB_VERSION);
            req.onupgradeneeded = (e) => {
                const db = e.target.result;
                if (!db.objectStoreNames.contains(STORE_ATTEMPTS)) {
                    db.createObjectStore(STORE_ATTEMPTS, { keyPath: "attemptKey" });
                }
                if (!db.objectStoreNames.contains(STORE_DRAFTS)) {
                    db.createObjectStore(STORE_DRAFTS, { keyPath: "paperId" });
                }
            };
            req.onsuccess = () => resolve(req.result);
            req.onerror = () => reject(req.error);
        });
    }

    async function saveDraftAnswers(paperId, answersObj) {
        const db = await openDB();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_DRAFTS, "readwrite");
            tx.objectStore(STORE_DRAFTS).put({
                paperId: String(paperId),
                answers: answersObj,
                updatedAt: Date.now()
            });
            tx.oncomplete = () => resolve(true);
            tx.onerror = () => reject(tx.error);
        });
    }

    async function loadDraftAnswers(paperId) {
        const db = await openDB();
        return new Promise((resolve) => {
            const tx = db.transaction(STORE_DRAFTS, "readonly");
            const req = tx.objectStore(STORE_DRAFTS).get(String(paperId));
            req.onsuccess = () => resolve(req.result ? req.result.answers : {});
            req.onerror = () => resolve({});
        });
    }

    async function queueOfflineSubmission(payload) {
        const db = await openDB();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_ATTEMPTS, "readwrite");
            tx.objectStore(STORE_ATTEMPTS).put({
                attemptKey: `${payload.paperId}_${Date.now()}`,
                url: payload.url,
                csrfToken: payload.csrfToken,
                formData: payload.formData,
                queuedAt: Date.now()
            });
            tx.oncomplete = () => resolve(true);
            tx.onerror = () => reject(tx.error);
        });
    }

    async function flushPendingSubmissions() {
        if (!navigator.onLine) return 0;
        const db = await openDB();
        const items = await new Promise((resolve) => {
            const tx = db.transaction(STORE_ATTEMPTS, "readonly");
            const req = tx.objectStore(STORE_ATTEMPTS).getAll();
            req.onsuccess = () => resolve(req.result || []);
            req.onerror = () => resolve([]);
        });

        let syncedCount = 0;
        for (const item of items) {
            try {
                const body = new URLSearchParams(item.formData);
                const res = await fetch(item.url, {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/x-www-form-urlencoded",
                        "X-CSRFToken": item.csrfToken
                    },
                    body: body.toString()
                });
                if (res.ok) {
                    const delTx = db.transaction(STORE_ATTEMPTS, "readwrite");
                    delTx.objectStore(STORE_ATTEMPTS).delete(item.attemptKey);
                    syncedCount++;
                }
            } catch (_) {
                // Keep queued until next online event
            }
        }
        return syncedCount;
    }

    window.SmartKidsOfflineCBT = {
        saveDraftAnswers,
        loadDraftAnswers,
        queueOfflineSubmission,
        flushPendingSubmissions
    };

    window.addEventListener("online", () => {
        flushPendingSubmissions().then((count) => {
            if (count > 0) {
                console.info(`Synced ${count} offline CBT submission(s) to SmartKids cloud.`);
            }
        });
    });
})();