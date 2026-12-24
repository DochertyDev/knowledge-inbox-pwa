# GitHub Pages release checklist

Pull requests to main and pushes to main run a clean Node 24 build and check
the 13 static files in `dist/`. They skip both upload and deployment. To repeat
the checks locally, start in a clean checkout and run `node build.mjs` followed
by `node check-pages.mjs`. Run `python test.py` separately for browser coverage.

The app uses relative links, manifest scope and worker registration. Serve
`dist/` directly at `/knowledge-inbox-pwa/` without an extra directory or
a base URL rewrite. Keep exports, evidence and browser profiles outside it.


## Only after explicit release approval

1. Verify the distribution notices are approved. Run `node package-notices.mjs`
   after the shell checks to rehearse the release-only step. It requires
   `LICENSE`, `THIRD_PARTY_NOTICES.md`, `licenses/Feather-MIT.txt` and
   `licenses/Lucide-ISC.txt` and checks the embedded icon credit before upload.
   Review the final main commit and its checks before changing visibility.
2. Once approved for public access, make only the new release repository public.
   In Settings → Pages select **GitHub Actions** as the source. Restrict the **github-pages**
   environment to main and configure a required reviewer if available.
3. In Actions → **Validate and publish Pages**, choose **Run workflow** on
   **main**, check **Publish the approved public release from main**, and run.
   Approve the environment deployment if prompted. Each subsequent release
   also requires a manual run. Keep the box clear for a validation-only run.
4. Open the deployment URL in a fresh profile. Verify the manifest and worker
   use the project path, wait for **App cached offline**, then test offline reload,
   an attachment and backup round-trip with synthetic data. Check installation
   and standalone relaunch on real target devices. Verify upgrades with a
   returning profile after closing all old app tabs.

[GitHub Pages workflow guidance](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)
