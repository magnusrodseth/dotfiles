// t3-visual-kit: draws data-* components so the agent writes numbers, not coordinates.
(() => {
  const nums = (s) => s.split(",").map((x) => Number(x.trim()));
  document.querySelectorAll("[data-spark]").forEach((el) => {
    const d = nums(el.dataset.spark);
    if (d.length < 2 || d.some(Number.isNaN)) return console.error("vk: bad data-spark", el.dataset.spark);
    const max = Math.max(...d), min = Math.min(...d), w = 100, h = 32;
    const line = d.map((y, i) => `${(i * w) / (d.length - 1)},${h - 2 - ((y - min) / (max - min || 1)) * (h - 4)}`).join(" ");
    const c = el.dataset.c || "var(--chart-1)";
    el.innerHTML = `<svg class="vk-spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">` +
      `<polygon points="0,${h} ${line} ${w},${h}" fill="${c}" opacity=".15"/>` +
      `<polyline points="${line}" fill="none" stroke="${c}" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>`;
  });
  document.querySelectorAll("[data-heat]").forEach((el) => {
    const d = nums(el.dataset.heat);
    if (d.some(Number.isNaN)) return console.error("vk: bad data-heat", el.dataset.heat);
    const max = Number(el.dataset.max) || Math.max(...d, 1);
    el.innerHTML = d.map((x) => `<span style="--v:${Math.min(x / max, 1).toFixed(2)}" title="${x}"></span>`).join("");
  });
})();
