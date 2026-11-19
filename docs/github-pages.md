# Publishing the front-end on GitHub Pages

The workflow is in place (`.github/workflows/pages.yml`) but the repository isn't on GitHub yet. Once it is:

1. **Create the repository and push.** For example `ycgs-lab/ycgs-tiler`:

   ```bash
   gh repo create ycgs-lab/ycgs-tiler --private --source . --push
   ```

   GitHub Pages on a private repository needs a paid plan (GitHub Team / Enterprise); otherwise make it public.

2. **Turn on Pages with GitHub Actions as the source:** Settings → Pages → Build and deployment → Source:
   *GitHub Actions*. Or:

   ```bash
   gh api -X POST repos/ycgs-lab/ycgs-tiler/pages -f build_type=workflow
   ```

3. **Give the workflow the front-end's configuration.** `frontend/config.json` (endpoints and Cognito ids, no
   secrets) is gitignored; the workflow writes it from the repository variable `FRONTEND_CONFIG`:

   ```bash
   just config && just frontend-data
   gh variable set FRONTEND_CONFIG --repo ycgs-lab/ycgs-tiler < frontend/config.json
   ```

   Update the variable after any change to the stacks' endpoints.

4. **Deploy:** push to `main` (changes under `frontend/`) or run the workflow by hand:

   ```bash
   gh workflow run pages --repo ycgs-lab/ycgs-tiler
   ```

   The site is then at `https://ycgs-lab.github.io/ycgs-tiler/` (the pages use relative URLs, so the path prefix
   needs no configuration).

5. **Sign in** on the page as `test` with the password in `.secrets/test.env`. Nothing else changes: every
   endpoint allows any origin (CORS `*`), since the JWT is what grants access. `dev-tokens.json` is never published
   (gitignored, and only read on localhost).

To restrict who can use the deployed site, add users to the Cognito pool (`users` in the `01-shared` stack, then
`just set-password <user>`), or narrow `cors_origins` on the direct endpoints to the Pages origin.

Also switch the ycgs-aws-infra stacks' module sources from the sibling-checkout path to
`github.com/ycgs-lab/ycgs-tiler//terraform/modules/<module>?ref=<tag>` once the repository is published.
