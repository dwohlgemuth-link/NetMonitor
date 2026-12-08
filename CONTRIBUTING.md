# Contributing

Thanks for your interest in NetMonitor. Bug reports, ideas and pull requests are welcome, in English or German.

## Report a bug

Open an [issue](https://github.com/dwohlgemuth-link/NetMonitor/issues/new/choose) with the bug report template. App
version, Windows version, router model and how the PC is connected help a lot. Logs and support reports contain IP
addresses and adapter details, so review them before posting.

Security problems do not belong in public issues; see [SECURITY.md](SECURITY.md).

## Share an idea or ask a question

Use [GitHub Discussions](https://github.com/dwohlgemuth-link/NetMonitor/discussions).

## Send a pull request

1. For larger changes, start a discussion or issue first.
2. Fork the repository and create a branch from `master`.
3. Keep the pull request focused on one topic.
4. Run `python -m unittest discover -s tests` (Python 3.14, see [README](README.md#build-from-source)).
5. The German text is the translation key: wrap new UI texts in `tr()` (or `N_()`) and add the English version to
   `netmonitor/i18n.py`. A test fails if one is missing.
6. Use drawn vector icons, no emoji or symbol characters.
7. Keep provider-specific values out of the code; they belong in the settings.
8. Say what you tested, and on which kind of connection.

Never commit databases, logs, CSV exports or your own settings.

Contributions are released under the [MIT License](LICENSE).
