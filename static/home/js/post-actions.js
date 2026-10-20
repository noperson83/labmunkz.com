(function () {
  function absoluteUrl(url) {
    return new URL(url, window.location.origin).toString();
  }

  async function copyToClipboard(text) {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }

    return false;
  }

  function setTemporaryLabel(button, label) {
    const original = button.dataset.originalLabel || button.textContent;
    button.dataset.originalLabel = original;
    button.textContent = label;
    window.setTimeout(function () {
      button.textContent = original;
    }, 1800);
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".share-btn[data-share-url]").forEach(function (button) {
      button.addEventListener("click", async function (event) {
        event.preventDefault();

        const shareUrl = absoluteUrl(button.dataset.shareUrl || button.href);
        const shareTitle = button.dataset.shareTitle || document.title;
        const shareText = button.dataset.shareText || "";

        if (navigator.share) {
          try {
            await navigator.share({
              title: shareTitle,
              text: shareText,
              url: shareUrl,
            });
            return;
          } catch (error) {
            if (error && error.name === "AbortError") {
              return;
            }
          }
        }

        try {
          if (await copyToClipboard(shareUrl)) {
            setTemporaryLabel(button, "Copied");
            return;
          }
        } catch (error) {
          // Fall through to opening the share URL.
        }

        window.location.href = shareUrl;
      });
    });
  });
})();
