export function webLink(value) {
  try {
    if (!/^https?:\/\/\S+$/i.test(value.trim())) return null;
    const url = new URL(value.trim());
    return url.hostname ? url : null;
  } catch {
    return null;
  }
}
