// These names are persistent backup keys.
export const landscapes = [
  'Aurora','Mesa','Lagoon','Lavender','Glacier','Volcano',
  'River','Moonrise','Savanna','Falls','Crater','Cape',
  'Prairie','Comet','Arch','Fjord','Orchard','Sail'
]

export function webLink(value) {
  try {
    if (!/^https?:\/\/\S+$/i.test(value.trim())) return null;
    const url = new URL(value.trim());
    return url.hostname ? url : null;
  } catch {
    return null;
  }
}

// A second scheme after a list separator or opening wrapper starts a new
// address, even without whitespace. Preserve ordinary commas and path groups.
const separator = /[,;|，；([{"'“‘«](?=https?:|(?:[a-z][a-z0-9+.-]*:)?\/\/)/i;

// The URL constructor repairs extra slashes, backslashes and some invalid
// escapes. Reject ambiguous input before turning saved text into navigation.
export function readerLink(text) {
  if (separator.test(text)) return null;
  const authority = /^https?:\/\/([^/?#]+)/i.exec(text)?.[1];
  // Fail closed if an ambiguous token still embeds a credentialed address.
  if (!authority || /:\/\/[^/?#]*@/.test(text) || authority.endsWith(':') ||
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
    else if (!/[.,!?;|:'"…。，！？；：’”»]/.test(last)) break;
    end--;
  }
  return token.slice(0,end);
}

export function* proseLinks(text) {
  for (const match of text.matchAll(/(?:^|[\s([{"'“‘«<])(https?:\/\/[^\s<>]+)/gi)) {
    let start = match.index + match[0].length - match[1].length;
    for (const part of match[1].split(separator)) {
      const raw = trimPunctuation(part);
      const url = raw.includes('"') ? null : readerLink(raw);
      if (url) yield {start,raw,url};
      // Advance over the original punctuation and the one-character separator.
      start += part.length + 1;
    }
  }
}
