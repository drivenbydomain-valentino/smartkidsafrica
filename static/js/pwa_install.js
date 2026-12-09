(function () {
  let deferredPrompt = null;

  function isStandalone() {
    return (
      window.matchMedia("(display-mode: standalone)").matches ||
      window.navigator.standalone === true
    );
  }

  function isIosSafari() {
    const ua = window.navigator.userAgent || "";
    const isIos = /iPad|iPhone|iPod/.test(ua) && !window.MSStream;
    const isWebkit = /WebKit/.test(ua);
    const isCriOSOrFxiOS = /CriOS|FxiOS/.test(ua);
    return isIos && isWebkit && !isCriOSOrFxiOS;
  }

  function syncInstallButtons() {
    const buttons = document.querySelectorAll("[data-pwa-install-btn]");
    const iosHints = document.querySelectorAll("[data-pwa-ios-hint]");

    if (isStandalone()) {
      buttons.forEach((btn) => {
        btn.style.display = "none";
      });
      iosHints.forEach((hint) => {
        hint.style.display = "none";
      });
      return;
    }

    buttons.forEach((btn) => {
      const mode = btn.getAttribute("data-pwa-install-btn");
      if (deferredPrompt) {
        btn.style.display = "";
        btn.disabled = false;
      } else if (mode === "always" || isIosSafari()) {
        btn.style.display = "";
        btn.disabled = false;
      } else {
        btn.style.display = "none";
      }
    });
  }

  async function handleInstallClick(event) {
    event.preventDefault();
    const hintBox = document.getElementById("skPwaIosModalHint");

    if (deferredPrompt) {
      deferredPrompt.prompt();
      try {
        await deferredPrompt.userChoice;
      } catch (_) {}
      deferredPrompt = null;
      syncInstallButtons();
      return;
    }

    if (isIosSafari()) {
      if (hintBox) {
        hintBox.style.display = hintBox.style.display === "none" ? "block" : "none";
      } else {
        alert('To install on iPhone/iPad: tap Share in Safari, then choose "Add to Home Screen".');
      }
      return;
    }

    if (hintBox) {
      hintBox.style.display = hintBox.style.display === "none" ? "block" : "none";
    }
  }

  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferredPrompt = e;
    syncInstallButtons();
  });

  window.addEventListener("appinstalled", function () {
    deferredPrompt = null;
    syncInstallButtons();
  });

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-pwa-install-btn]").forEach((btn) => {
      btn.addEventListener("click", handleInstallClick);
    });
    syncInstallButtons();
  });
})();