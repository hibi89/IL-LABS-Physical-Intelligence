for (const name of [
  "settings",
  "physics",
  "reader",
  "io",
  "study",
  "analysis",
  "archive",
  "measure",
  "retest",
  "windows",
  "batch",
])
  require("./" + name + ".js");
module.exports = globalThis.ILTouch;
