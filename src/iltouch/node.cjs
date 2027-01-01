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
])
  require("./" + name + ".js");
module.exports = globalThis.ILTouch;
