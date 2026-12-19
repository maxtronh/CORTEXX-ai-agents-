# TIMELORE GitHub presentation setup

## Repository showcase

The holographic repository presentation is implemented through:
- `assets/timelore-neural-banner.svg`: original, self-hosted SVG banner.
- Root `README.md`: visual identity, verified architecture summary, Mermaid overview and live repository badges.
- `PROFILE_README.md`: prepared GitHub profile README content.

The README uses GitHub's official Actions workflow badge for the existing `.github/workflows/ci.yml`. Stars, forks and issues badges are GitHub-derived counters. No fabricated release, coverage, uptime, security or production-readiness badges are included.

## Activate the GitHub profile README

GitHub displays a profile README only when a public repository exists with the exact same name as the account username.

1. Open https://github.com/new while signed in as `maxtronh`.
2. Create a **Public** repository named exactly `maxtronh`.
3. Initialize it with a README, or create an empty repository.
4. Copy the complete contents of this directory's `PROFILE_README.md` into the new repository's root `README.md`.
5. Commit the file. GitHub should display it on https://github.com/maxtronh.

The available GitHub connection can modify files in the existing TIMELORE repository, but it does not expose a repository-creation action. Therefore the special profile repository cannot be created by this change set. The profile README content is prepared and ready for that one-time GitHub UI step.

## Set the repository social preview

After merging the presentation PR:
1. Open the TIMELORE repository on GitHub.
2. Go to **Settings → General → Social preview**.
3. Upload `assets/timelore-neural-banner.svg` if GitHub accepts the SVG; otherwise export the same design as a PNG at 1280×640 and upload it.
4. Save and verify the repository link preview.

## Verification notes

- The CI badge points to the existing `ci.yml` workflow on `main`.
- No new workflow was added, so application build/test behavior is unchanged.
- Mermaid diagrams are documentation-only and do not alter runtime behavior.
- External shields.io badges are limited to GitHub repository counters; the CI status comes from GitHub Actions itself.
