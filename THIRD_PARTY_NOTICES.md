# Third-party notices and exclusions

The [project MIT license](LICENSE) covers only original code and documentation
owned by DochertyDev. It grants no rights to third-party material, artwork or
screenshots listed below, or to content people save in the app.

## UI icons

[The sprite](src/icons.svg) identifies Lucide 0.468.0. Its embedded ISC notice
credits the portions from Feather under MIT. Preserve both notices with copies.

- [Lucide ISC notice](licenses/Lucide-ISC.txt) from [Lucide 0.468.0](https://github.com/lucide-icons/lucide/blob/0.468.0/LICENSE).
- [Feather MIT notice](licenses/Feather-MIT.txt) from [Feather v4.29.2](https://github.com/feathericons/feather/blob/v4.29.2/LICENSE).
  This is a supplemental upstream notice. The sprite does not identify a Feather release.

Comparing SVG child elements and attributes with the
[lucide-static 0.468.0 package](https://registry.npmjs.org/lucide-static/-/lucide-static-0.468.0.tgz)
matched all 41 symbols, including `CheckSquare` as `square-check-big`.
`Settings` and `Paperclip` use the upstream `settings` and `paperclip` geometry.

## Artwork and screenshots

The README logo, launcher icons, favicon, inline illustrations and covers
are included with permission to distribute them with Knowledge Inbox.
The nine [screenshots](docs/review/README.md) show synthetic examples.
The project MIT license does not grant separate rights to these assets.

## Distribution

The browser uses local modules and installed system fonts. No font files,
external JavaScript packages or remote stylesheets are bundled. The build
uses Node.js built-ins. Python, Playwright and Chromium are test tools only.
The documentation images stay outside the app build.

For a static distribution, start with no `dist/` directory. Run
`node build.mjs`, `node check-pages.mjs` and then `node package-notices.mjs`.
The last step checks the embedded Lucide notice and Feather credit in
`dist/index.html` and copies `LICENSE`, this document and both license files
into `dist/`. Include all four files with the shell. Source and review links
in this document refer to the source tree.
