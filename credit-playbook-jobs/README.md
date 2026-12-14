# The Credit Playbook Jobs

Standalone static job board for Vercel. This export includes the December 14, 2026 listings snapshot, search, role and company filters, overlapping company categories, compensation ranges, and existing links to the newsletter. All browser assets and job data are under `public/`.

## Deploy to Vercel

1. Unzip the archive and put the contents of the `credit-playbook-jobs` folder in a Git repository.
2. In Vercel, choose **Add New → Project** and import that repository. Use the folder containing `vercel.json` as the Root Directory.
3. Deploy. The configuration uses the **Other** preset, serves `public`, and skips install and build commands. The site needs no environment variables or database.

[Import a Git project](https://vercel.com/docs/getting-started-with-vercel/import) · [Vercel project configuration](https://vercel.com/docs/project-configuration/vercel-json)

## Preview locally

With Node.js installed, run this from the folder containing `package.json`.

```bash
npm run dev
```

Open `http://127.0.0.1:3000/`. The preview uses Node's built-in modules.

## Refresh the listings

The bundled data is a snapshot. To fetch a new snapshot, run the scripts below from the project folder with Python 3.10+ and curl. Each script writes its own JSON file under `public/`. Review the changed files before committing and redeploying.

```bash
python3 scripts/refresh/refresh.py
python3 scripts/refresh/refresh_structured.py
python3 scripts/refresh/refresh_gap.py
```

The scripts use public sources and skip titles with CLO or CLOs. Some employer feeds can be temporarily unavailable. The deployment configuration does not schedule refreshes.

## Weekly automatic refresh

The GitHub Actions workflow runs each Thursday at **8:17 a.m. Eastern**, including during daylight saving time. Once connected, it refreshes the three data feeds, commits updated snapshots, and asks Vercel to deploy. A failed feed keeps its previous snapshot. If all three fail, the workflow stops before deployment.

One-time setup:

1. Import the GitHub repository into Vercel. The repository's default branch should also be the Vercel production branch.
2. In the Vercel project, open **Settings → Git → Deploy Hooks**. Create a hook for the production branch.
3. In GitHub, open **Settings → Secrets and variables → Actions** and add a repository secret named `VERCEL_DEPLOY_HOOK` containing the hook URL. Keep the URL private.
4. Under **Actions → Refresh the job board**, choose **Run workflow** on the default branch. Check the Actions log and the Vercel deployment to confirm the setup.

The workflow needs Actions to be enabled and permission to push to the default branch. If your branch rules block direct pushes, an administrator will need to approve a workflow-compatible Git policy. GitHub schedules may start late, and public-repository schedules can be disabled after 60 days without activity.

[GitHub scheduled workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) · [Vercel Deploy Hooks](https://vercel.com/docs/deploy-hooks)
