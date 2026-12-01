const charts = new Map();
export function chart(canvas, config) {
  if (!window.Chart) { canvas.replaceWith(Object.assign(document.createElement('p'), {className: 'muted small', textContent: 'Chart library not loaded (offline?).'})); return null; }
  if (charts.has(canvas)) charts.get(canvas).destroy();
  const c = new window.Chart(canvas, config);
  charts.set(canvas, c);
  return c;
}
