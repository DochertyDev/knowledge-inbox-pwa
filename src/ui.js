export function node(tag, text, cls) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (cls) element.className = cls;
  return element;
}
export function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href', '#' + name);
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}
export function stamp(value, full = false) {
  const date = new Date(value);
  const time = node('time');
  time.dateTime = date.toISOString();
  time.title = date.toLocaleString();
  const today = new Date();
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  if (full)
    time.textContent = date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  else if (date.toDateString() === today.toDateString())
    time.textContent = date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  else if (date.toDateString() === yesterday.toDateString()) time.textContent = 'Yesterday';
  else
    time.textContent = date.toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric',
      year: date.getFullYear() === today.getFullYear() ? undefined : 'numeric',
    });
  return time;
}
