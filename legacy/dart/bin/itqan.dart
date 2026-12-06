import 'dart:io';

import 'package:quran_pm/quran_pm.dart';

/// The old `itqan` command: a note about the new name, then quran_pm's launcher.
Future<void> main(List<String> args) async {
  stderr.writeln('Note: itqan-cli is now quran-pm, and the `itqan` command is now `quran-pm`. '
      '`itqan` still works for now. See https://github.com/Itqan-community/quran-pm#renamed-from-itqan-cli');
  exit(await run(args));
}
