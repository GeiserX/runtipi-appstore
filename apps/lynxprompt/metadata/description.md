LynxPrompt is a self-hosted platform for AI IDE and tool configuration files. Browse, store, version and share AGENTS.md, CLAUDE.md, .cursorrules and more in a web UI. It has sign-in by email link, GitHub or passkey, teams, a CLI and a VS Code extension.

## Signing in

The app needs one way to sign in. Set either of these in the app's settings:

- **SMTP**: LynxPrompt mails a sign-in link. Set the host, and the user and password if your mail server asks for them. Use port 465 if your server offers it: the connection is then always encrypted. On port 587 it is encrypted only when the server offers that.
- **GitHub OAuth**: set the client id and secret. The callback address is `<your LynxPrompt address>/api/auth/callback/github`.

The account whose address is **Superadmin Email** becomes the administrator when it signs in.

## Updating from 2.0.75

**Keep the backup switch on when you update.** The first start changes the databases by itself, and only a backup brings you back to 2.0.75.

Your blueprints, accounts and teams stay. These things go away:

- The built-in AI builder was removed in 4.0.0.
- Old subscription plans, the list of known devices and the device details of sessions are deleted.
- The instance no longer registers itself with the LynxPrompt federation.
