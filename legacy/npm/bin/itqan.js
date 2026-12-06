#!/usr/bin/env node
"use strict";

// The old `itqan` command: a note about the new name, then quran-pm's `quran` command.
console.error(
  "Note: itqan-cli is now quran-pm, and the `itqan` command is now `quran-pm`. " +
    "`itqan` still works for now. See https://github.com/Itqan-community/quran-pm#renamed-from-itqan-cli",
);
require("quran-pm/bin/quran-pm.js");
