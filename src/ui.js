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

// Use the same literal lowercase comparison as store.search. When lowercasing
// expands a character (e.g. İ), map offsets back to the original text once.
function* matches(text, query) {
  if (!query) return
  const lower = text.toLowerCase()
  let source = 0, folded = 0
  function offset(index, roundUp) {
    if (lower.length === text.length) return index
    while (folded < index) {
      const character = String.fromCodePoint(text.codePointAt(source))
      const next = folded + character.toLowerCase().length
      if (!roundUp && next > index) break
      folded = next
      source += character.length
    }
    return source
  }
  for (let i = lower.indexOf(query); i !== -1; i = lower.indexOf(query,i+query.length)) {
    yield [offset(i),offset(i+query.length,true)]
  }
}

export function resultTitle(title, query) {
  const strong = node('strong')
  let cursor = 0
  for (const [start,end] of matches(title,query)) {
    strong.append(title.slice(cursor,start),node('mark',title.slice(start,end)))
    cursor = end
    // Bound DOM work for imported titles with many repeated hits.
    if (strong.childElementCount >= 64) break
  }
  strong.append(title.slice(cursor))
  return strong
}

export function passage(text, query) {
  const hit = matches(text,query).next().value
  if (query && !hit) return null
  const [start,end] = hit || [0,0]
  // Keep the hit near the front even in a single Compact line.
  let from = Math.max(0,start-10)
  if (from && !/\s/.test(text[from-1])) {
    const space = text.slice(from,start).search(/\s/)
    if (space !== -1 && from+space+1 < start) from += space+1
  }
  if (/[\uDC00-\uDFFF]/.test(text[from])) from--
  let to = Math.min(text.length,from+140)
  if (/[\uD800-\uDBFF]/.test(text[to-1])) to--
  const span = node('span',from ? '…' : '',hit ? 'excerpt' : 'quote')
  span.append(text.slice(from,start))
  if (hit) span.append(node('mark',text.slice(start,Math.min(end,to))))
  if (end < to) span.append(text.slice(end,to))
  if (to < text.length) span.append('…')
  return span
}
