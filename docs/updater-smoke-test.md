# Updater smoke test

Use this procedure to verify the desktop updater against a new commit on the current branch.

1. Start JARVIS from a Git checkout with no tracked-file modifications.
2. Confirm the checkout has an upstream branch configured.
3. Publish a new fast-forward commit to that upstream branch without changing the running checkout.
4. In JARVIS, select **CHECK FOR UPDATES** and confirm that the update is detected and installed.
5. Restart JARVIS so the process loads the updated files.
6. Check the Git status and confirm the checkout is up to date.

The updater does not overwrite tracked local modifications and does not force-reset the working tree.
