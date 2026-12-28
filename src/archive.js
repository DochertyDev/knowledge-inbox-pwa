// A strict subset of ustar. Only fixed ASCII paths derived from array
// positions enter the headers. Original filenames live in the manifest.
const block = 512;
const limit = 64 * 1024 * 1024;
const manifestLimit = 4 * 1024 * 1024;
const recordLimit = 1024 * 1024 - 8192;
const encoder = new TextEncoder();
const pad = (size) => (block - size % block) % block;
const invalid = () => { throw Error('Invalid or damaged Knowledge Inbox archive.'); };

function header(name, size) {
  const bytes = new Uint8Array(block);
  const put = (offset, value) => bytes.set(encoder.encode(value), offset);
  put(0, name);
  put(100, '0000600');
  put(108, '0000000');
  put(116, '0000000');
  put(124, size.toString(8).padStart(11, '0'));
  put(136, '00000000000');
  put(148, '        ');
  put(156, '0');
  put(257, 'ustar');
  put(263, '00');
  const sum = bytes.reduce((n, byte) => n + byte, 0);
  put(148, sum.toString(8).padStart(6, '0') + '\0 ');
  return bytes;
}

export async function digest(blob) {
  const hash = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer());
  return Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

function* entries(manifest) {
  if (manifest?.version !== 5 || !Array.isArray(manifest.captures)) invalid();
  for (const [i, row] of manifest.captures.entries()) {
    if (!Array.isArray(row?.files) || row.files.length > 5) invalid();
    if (row.files.length && new Blob([JSON.stringify(row)]).size > recordLimit)
      throw Error('A record is too large for file restore.');
    let total = 0;
    for (const [j, file] of row.files.entries()) {
      if (!Number.isSafeInteger(file?.size) || file.size < 0 ||
          (total += file.size) > 10 * 1024 * 1024) invalid();
      yield { path: 'files/' + i + '/' + j, row, file, index: j };
    }
  }
}

// Two metadata headers, one checksum block and two end blocks.
const overhead = size => 5 * block + size + pad(size);
const fileSize = size => block + size + pad(size);

// Count each UTF-8 row once. Commas belong only between rows in the same part.
export function planArchives(captures) {
  const empty = encoder.encode(JSON.stringify({version:5, captures:[]})).length;
  const parts = [], excluded = [];
  let rows = [], json = empty, files = 0;
  for (const row of captures) {
    const bytes = encoder.encode(JSON.stringify(row)).length;
    const payload = row.files.reduce((sum, file) => sum + fileSize(file.size), 0);
    if ((row.files.length && bytes > recordLimit) || empty + bytes > manifestLimit ||
        overhead(empty + bytes) + payload > limit) {
      excluded.push(row);
      continue;
    }
    const next = json + bytes + (rows.length ? 1 : 0);
    if (next > manifestLimit || overhead(next) + files + payload > limit) {
      parts.push(rows);
      rows = [];
      json = empty;
      files = 0;
    }
    json += bytes + (rows.length ? 1 : 0);
    files += payload;
    rows.push(row);
  }
  if (rows.length || !captures.length) parts.push(rows);
  return {parts, excluded};
}

export async function pack(manifest, download) {
  const json = new Blob([JSON.stringify(manifest)]);
  if (json.size > manifestLimit) throw Error('The manifest exceeds 4 MiB.');
  const checksum = new Blob([await digest(json) + '  manifest.json\n']);
  let size = overhead(json.size);
  const parts = [];
  function append(name, blob) {
    parts.push(header(name, blob.size), blob, new Uint8Array(pad(blob.size)));
  }
  for (const { file } of entries(manifest)) size += fileSize(file.size);
  if (size > limit) throw Error('Archive exceeds 64 MiB.');
  append('manifest.json', json);
  append('manifest.sha256', checksum);
  for (const { path, row, file, index } of entries(manifest)) {
    const blob = await download(row.id, index);
    if (blob?.size !== file.size || await digest(blob) !== file.sha256)
      throw Error('An attachment changed or is damaged. Try exporting again.');
    append(path, blob);
  }
  return new Blob([...parts, new Uint8Array(2 * block)], { type: 'application/x-tar' });
}

// Reject arbitrary tar features, alternate paths and trailing entries. Slices
// keep binary contents out of the JSON and avoid copying file bytes.
export async function unpackArchive(source) {
  if (source.size > limit) throw Error('Archive exceeds 64 MiB.');
  let offset = 0;
  async function take(path, size) {
    const bytes = new Uint8Array(await source.slice(offset, offset + block).arrayBuffer());
    if (bytes.length !== block) invalid();
    if (size === undefined) {
      size = parseInt(new TextDecoder().decode(bytes.slice(124, 135)), 8);
      if (!Number.isSafeInteger(size) || size < 1 || size > manifestLimit) invalid();
    }
    const expected = header(path, size);
    if (!bytes.every((byte, i) => byte === expected[i])) invalid();
    offset += block;
    const blob = source.slice(offset, offset + size);
    if (new Uint8Array(await source.slice(offset+size,offset+size+pad(size)).arrayBuffer()).some(Boolean)) invalid();
    offset += size + pad(size);
    if (offset > source.size) invalid();
    return blob;
  }
  const json = await take('manifest.json');
  const checksum = await take('manifest.sha256', 80);
  if (await checksum.text() !== await digest(json) + '  manifest.json\n') invalid();
  const manifest = JSON.parse(await json.text());
  const parts = new Map();
  for (const { path, row, file } of entries(manifest)) {
    const blob = await take(path, file.size);
    if (await digest(blob) !== file.sha256) invalid();
    if (!parts.has(row)) parts.set(row, []);
    parts.get(row).push(blob);
  }
  if (source.size !== offset + 2 * block ||
      new Uint8Array(await source.slice(offset).arrayBuffer()).some(Boolean)) invalid();
  return { manifest, parts };
}
