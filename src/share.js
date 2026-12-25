export function webLink(value) {
  try {
    if (!/^https?:\/\/\S+$/i.test(value.trim())) return null;
    const url = new URL(value.trim());
    return url.hostname ? url : null;
  } catch {
    return null;
  }
}

// The URL constructor repairs extra slashes, backslashes and some invalid
// escapes. Reject ambiguous input before turning saved text into navigation.
export function readerLink(text) {
  const authority = /^https?:\/\/([^/?#]+)/i.exec(text)?.[1];
  if (!authority || authority.includes('@') || authority.endsWith(':') ||
      /[\\\p{Cc}\p{Cf}]|%(?![\da-f]{2})/iu.test(text)) return null;
  const url = webLink(text);
  if (!url || url.username || url.password) return null;
  // URL already validates IPv6 and converts international names to ASCII.
  if (!url.hostname.startsWith('[')) {
    const host = url.hostname.replace(/\.$/,'');
    if (host.length > 253 || host.split('.').some(label =>
      !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(label))) return null;
  }
  return url;
}

const pairs = {')':'(', ']':'[', '}':'{'};
function trimPunctuation(token) {
  // Keep balanced brackets in paths and IPv6 hosts. Count once even for
  // captures ending in thousands of punctuation characters.
  const balance = {'(':0, '[':0, '{':0};
  for (const c of token) {
    if (c in balance) balance[c]++;
    if (c in pairs) balance[pairs[c]]--;
  }
  let end = token.length;
  while (end) {
    const last = token[end-1];
    if (last in pairs && balance[pairs[last]] < 0) balance[pairs[last]]++;
    else if (!/[.,!?;:'"…。，！？；：’”»]/.test(last)) break;
    end--;
  }
  return token.slice(0,end);
}

export function* proseLinks(text) {
  for (const match of text.matchAll(/(?:^|[\s([{"'“‘«<])(https?:\/\/[^\s<>]+)/gi)) {
    const raw = trimPunctuation(match[1]);
    if (raw.includes('"')) continue;
    const url = readerLink(raw);
    if (url) yield {start:match.index + match[0].length - match[1].length,raw,url};
  }
}
