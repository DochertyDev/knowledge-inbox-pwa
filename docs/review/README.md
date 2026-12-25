# Responsive design review

Chromium screenshots use synthetic links, notes and files in isolated profiles. All views here were captured offline. None of these review images are part of the app shell.

## Install icons

![The inbox fits inside the dashed safe circle, circular and squircle masks, and rounded Apple touch preview](install-icons.png)

These simulated crops use the shipped PNGs. The 512px general icon also serves as the maskable icon. The artwork reaches 199.02px from the center, within the 204.8px safe radius. The 180px Apple touch icon is a square resize of the same image. Each platform applies its own corner shape.

For a device check, install from the project directory after **App cached offline** appears. Check the launcher icon for clipping. Open it and confirm the app runs standalone. Close it, disconnect the device, then reopen from that same icon and try a sample capture.

## Desktop · 1366 × 850

![Six-line preview with a personal note](desktop-reading.png)
![Expanded text with keyboard focus on a link below the preview](desktop-reading-expanded.png)
![Quick Save with multiple categories and suggestions](categories-desktop.png)
![Compact results after selecting a reader category](filtered-desktop.png)

![Combined filters and reader](desktop-combined-filters.png)
![Title, note, body and filename results](desktop-passages.png)
![Inbox and reader](desktop-inbox.png)
![Quick Save](desktop-quick.png)
![Duplicate link warning over a Quick Save draft](duplicate-desktop.png)
![Edit capture](desktop-editor.png)
![Gallery and reader in dark mode](desktop-gallery.png)

## Mobile · 390 × 844

![Six-line preview with a personal note](mobile-reading.png)
![Expanded text with keyboard focus on a link below the preview](mobile-reading-expanded.png)
![Quick Save with multiple categories and suggestions](categories-mobile.png)
![Compact results after selecting a reader category](filtered-mobile.png)

![Combined filters and results](mobile-combined-filters.png)
![Dark Gallery with matching passages and body previews](mobile-passages.png)
![Duplicate link warning on mobile](duplicate-mobile.png)

| Quick Save | Inbox | Reader |
| --- | --- | --- |
| ![Capture](mobile-quick.png) | ![Inbox](mobile-inbox.png) | ![Reader](mobile-detail.png) |

| Edit capture | Dark gallery |
| --- | --- |
| ![Editor](mobile-editor.png) | ![Gallery](mobile-gallery.png) |

The phone views use Chromium touch emulation. Installation, soft keyboard behavior and launcher recovery on physical hardware still need review.

## Edit on a small phone · 320 × 568

![Note and category labels, attached file and Save changes after scrolling](mobile-editor-files.png)

## Local image previews

| Quick Save | Saved capture |
| --- | --- |
| ![Desktop draft with a sunset thumbnail](desktop-image-draft.png) | ![Desktop result and reader with the same sunset](desktop-image-reader.png) |
| ![Mobile draft with a sunset thumbnail](mobile-image-draft.png) | ![Mobile reader showing the full sunset](mobile-image-reader.png) |

## Local inbox unavailable

The app has launched offline. A draft with an attachment stays in Quick Save while the list offers Retry.

![Desktop inbox with a local storage error and an unsaved draft](desktop-load-error.png)
![Phone layout with Retry under Recent](mobile-load-error.png)

## Attachment filename search

Offline results for `attachment.txt` after reloading a capture with two files.

![Desktop search at 1366 × 850](desktop-filename-search.png)
![Mobile search at 360 × 560](mobile-filename-search.png)

## Keyboard search

After typing “bay” and pressing ↓ twice, focus is on the second match. Enter opens Bay west and Escape from the row returns to search.

![Desktop search with focus on Bay west](desktop-search-focus.png)
![Mobile search with focus on Bay west](mobile-search-focus.png)

## Keyboard focus after starring a capture

The focus ring stays on the Bay north star after Space. Pressing Space again removes the star.

![Desktop star with keyboard focus](desktop-star-focus.png)
![Mobile star with keyboard focus](mobile-star-focus.png)

## Undo a move

Two captures were archived from a filtered Starred list. The third was already archived. Undo moves just the first two back to the inbox.

![Desktop archive confirmation beside the reader](desktop-undo.png)
![Mobile archive confirmation above the list](mobile-undo.png)

## Loading more results

The inbox shows the first 50 of 859 matches. Pressing ↓ on the last result focuses Load more. Enter adds the next 50 and focuses the first new result.

![Desktop list and reader with focus on Load more](desktop-load-more.png)
![Load more above the phone dock](mobile-load-more.png)
