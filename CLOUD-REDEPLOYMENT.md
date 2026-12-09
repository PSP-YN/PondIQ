# Cloud redeployment and recovery

This file records how to recreate the hosted deployment for **PondIQ (Vercel project `pondiq`, Render service `pondiq-api-gg5w`, Neon project `pondiq-prod`)**. It deliberately contains no credentials or secret values.

## Source of truth
- Git repository: https://github.com/PSP-YN/PondIQ
- Keep the source repository and its history; cloud cleanup does not require deleting GitHub code.
- Before redeploying, inspect the repository's current README, lockfile, deployment manifests, and `.env.example`. Do not copy production secrets into Git.

## Redeploy
1. Restore/create the provider project using the project name recorded above.
2. Connect this GitHub repository and select its default branch.
3. Let the provider detect the framework and build settings from the repository. If detection is wrong, use the scripts and output directory declared in `package.json`, the lockfile, and any provider manifest.
4. Recreate required environment variables from `.env.example` and application documentation. Retrieve secret values from the owner's password manager or an authorized backup; never guess or commit them.
5. Apply database migrations from the repository's migration directory before directing traffic to the new deployment.
6. Deploy a preview, run the documented tests and health checks, then promote to production and reattach domains.

## Database and external services
- Recreate provider resources only after confirming the intended region, plan, database version, and backup/restore requirements.
- Use the repository's migration files and seed scripts. Do not assume a newly created database contains previous production data.
- Rotate credentials after a restore and update all consuming services together.

## Verification checklist
- [ ] Build succeeds from a clean checkout.
- [ ] Required environment variables are present (names only; values remain secret).
- [ ] Database migrations complete successfully.
- [ ] Health endpoint and critical user flows pass.
- [ ] Domain, TLS, CORS, OAuth redirect URLs, and webhooks are updated.
- [ ] Logs show no startup or runtime errors.

## Cleanup note
The associated cloud resource may be removed during the owner's infrastructure cleanup. This document preserves the redeployment procedure; it does not preserve production data, provider secrets, custom domains, or third-party account configuration.
