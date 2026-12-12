(() => {
  "use strict";
  const root = document.getElementById("language-screenshots");
  if (!root) return;
  const picker = root.querySelector("select");
  const data = JSON.parse(document.getElementById("quvo-language-data").textContent);
  const cards = Array.from(root.querySelectorAll(".q-localized-shot"));
  const base = root.dataset.imageBase;
  function show() {
    const choice = data[picker.value];
    if (!choice) return;
    cards.forEach((card, i) => {
      const shot = choice.images[i], image = card.querySelector("img"), link = card.querySelector("a");
      image.src = base + shot.file; image.alt = shot.alt;
      image.width = shot.width; image.height = shot.height;
      link.href = image.src;
      link.setAttribute("aria-label", "Open full-size " + shot.alt);
    });
    root.querySelector("[role=status]").textContent = choice.name + " · " + choice.native + " · Tap a screenshot to see it full size.";
  }
  picker.disabled = false;
  picker.addEventListener("change", show);
})();
