# Knowledge Inbox

Save links, notes and files on your device. Search and organize them offline, without an account.

<p align="center">
  <a href="https://dochertydev.github.io/knowledge-inbox-pwa/"><img src="docs/inbox.svg" alt="Open Knowledge Inbox" width="96" height="96" /></a>
</p>

[Open Knowledge Inbox](https://dochertydev.github.io/knowledge-inbox-pwa/)

![Desktop inbox with five sample captures and a field trip note open in the reader](docs/review/desktop-inbox.png)

[See the mobile inbox and other layouts](docs/review/README.md)

## Install

1. While online, open the site from the logo above in Chrome.
2. Wait for **App cached offline**, then choose **Install app** or **Add to Home screen** in Chrome’s menu.
3. Launch Knowledge Inbox from its icon. You can now save and search offline.

**App cached offline** confirms that the app can launch offline. Your captures load separately. If the inbox cannot load, keep this tab open and choose **Retry** after following the instructions in the list. You can keep drafting while Save and Backups are unavailable.

If the offline cache is incomplete, finish saving drafts and let transfers complete in all tabs. Reconnect and reload. Inbox checks missing files against the installed version before caching them. If **Update ready** appears, close all Inbox tabs and installed windows after saving, then reopen Inbox.

## Everyday use

- **Quick Save** opens above recent captures on your phone. On desktop, select **Quick Save** beside the inbox. Paste a link, write a thought or attach a file, then choose **Save**. A file-only capture without a title displays the first filename.
- **Paste a screenshot** into a Quick Save field to attach it. If the clipboard includes both image files and text, only the images are added. Your draft text stays unchanged. Inbox uses only the files provided when you paste. If your phone or browser offers no Paste action or supplies only text or a link, use **Attach files** (paperclip) to choose the image. Pasted and chosen files share the same limit of five files and 10 MiB total.
- **Automatic artwork** previews the first readable PNG, JPEG, GIF, WebP, AVIF or BMP attachment supported by your browser. Choose one of six landscapes, select **Show 18 more landscapes**, or preview a symbol in one of five colors, then select **Apply** to update the editor. **Save** stores the change. Cancel or press Escape to discard the preview. Previews use local files only.
- **Drafts** recover new Quick Save entries on reload in the same tab when session storage is available. Only file names and sizes are kept. Reselect files or choose **Remove missing files** before saving. **Clear draft**, confirmed discard and successful save remove the draft. Edits and backups exclude drafts.
- **Reading** shows the first six lines of long text so your note stays close. Choose **Show more** to read the rest or **Show less** to collapse it. Tabbing to a link below the preview expands the text automatically. **Copy text** and **Copy link** copy the full original even while collapsed. The reader makes HTTP and HTTPS addresses clickable without fetching them. Addresses containing sign-in credentials stay plain text.
- **Duplicate links** are checked locally in Inbox and Archive. Only an exact web address matches after trimming surrounding spaces, including the query string. Choose **Open existing** to read a saved capture without leaving your draft, close the dialog to keep editing, or choose **Save another** to keep both.
- **Inbox** shows active captures. Star a favorite, add categories or archive a finished item. Choose **All** on mobile or **Search all** on desktop to include archived captures.
- **Categories** in Quick Save and Edit accepts a name with **Add** or Enter. Use the down arrow to browse suggestions and Enter to choose one, or select a category chip to remove it. You can also paste comma-separated names. Each name can contain up to 100 characters. Select a category in the reader to filter the list while keeping your other filters. Compact rows show the matching category and how many more are attached.
- **Load more** adds up to 50 results at a time and moves focus to the first new result. The total includes all matches. Changing search, filters, scope or sort starts again with the first 50.
- **Select** lets you check individual results with Space or choose **Select visible** for all loaded results. Newly loaded results start unchecked. Archive or restore eligible captures, or add or remove one category. Each action saves as a single batch. Filtering drops hidden selections. Cancel or Escape exits selection.
- **Undo** above the results reverses the latest archive or restore in this tab, including a batch. It stays available until you dismiss it, move more captures or reload. If a capture changed or was deleted, the whole reversal stops. Review the refreshed list and move captures again as needed. For a storage error, resolve the issue and choose **Undo** again.
- **Search** matches titles, links, text, notes, categories and any part of a saved attachment filename. Results highlight matching title text and show a short passage from a matching note or body. Gallery cards preview the body when a titled text capture has no note. File contents stay out of search. Select a result to read or edit it. Opening an external link requires a connection. The inbox saves the address only.
- **Filters** combine type, category (including Uncategorized), note status and capture date with your search. Blank or whitespace-only notes count as missing. Today and the last 7 or 30 days include today and start at local midnight, even across daylight saving changes. Remove a filter individually or choose **Clear all** to reset search and filters while keeping the scope and date order.
- **Back and Forward** work offline. Returning from a capture restores the list, search, filters, order and position. Up to 50 navigation entries, including searches and row IDs, can be kept in tab storage for reloads. The address stays unchanged.

Press `Ctrl+K` or `⌘+K` to focus search, or `/` to search all captures. Use ↑ and ↓ to move between the search field and results. Press Enter in the field to open the first result or on a result to open it. Escape returns focus from a result to the search field.

Press `N` for Quick Save and `Ctrl+Enter` or `⌘+Enter` to save.

## Backups and device transfer

Your library stays in this browser profile. It does not sync automatically. Clearing browser data, losing the device or running out of storage can put your only copy at risk.

1. Open **⋯ → Backups → Download TAR** regularly and before moving devices. If numbered parts appear, download every part. Keep the unencrypted files together somewhere private, separate from the device.
2. In the destination browser, open **⋯ → Backups → Choose backup** and select the TAR. For a set, repeat for each part in any order. Check the captures and open a few attachments before clearing the old library.

JSON includes text and metadata but omits file contents. JSON restore skips file-only captures. If you restored JSON first, choose the matching TAR to recover missing files. Restore keeps current edits and attachments. It counts new captures as restored, unchanged captures without conflicts as skipped, and files added to existing captures as recovered.

If a filename is already in use with different contents, the capture dates differ, or a file would exceed the attachment limits, choose **Keep local** or **Download backup copy** to save the file separately. Neither option replaces a local file. Importing the same TAR again leaves recovered files in place and reports any remaining conflicts.

Anyone sharing the browser profile may see your captures. Other apps on the same web origin can also access browser storage. Use sample data when trying the app. You can request persistent storage under **Backups**, but you still need a backup.

<details>
<summary>Storage limits and compatibility</summary>

- Each capture supports up to five files totaling 10 MiB, 512 KiB of text and 20 categories.
- TAR v5 includes attachment checksums and allows 64 MiB per archive with a 4 MiB manifest. Larger libraries split into independent TARs. Each capture stays with all its files. If a capture exceeds the individual record limit, Backups lists it separately. Copy its text and details, download its attachments and recreate it manually. JSON v4 has a 64 MiB limit and cannot restore attachment bytes.
- Both formats preserve categories, stars, archive status and cover choices. Older versions show the 18 additional landscapes and colored symbols as Automatic. Appearance settings stay in the current browser. Other editions may use fields this app ignores.

</details>

<details>
<summary>Developer checks</summary>

Build with `node build.mjs` using Node 24 and a clean `dist/` directory. Run `python test.py` with Python 3, Playwright and Chromium on the path, or set `CHROMIUM` to its executable. The tests use temporary browser profiles and synthetic data at the root and a project subpath.

</details>

## License

DochertyDev’s original code and documentation are available under the [MIT License](LICENSE). See [third-party notices and exclusions](THIRD_PARTY_NOTICES.md) for icon licenses and artwork terms.
