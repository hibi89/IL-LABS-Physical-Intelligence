for (const name of [
  "settings",
  "physics",
  "reader",
  "io",
  "study",
  "analysis",
  "archive",
])
  require("./" + name + ".js");
module.exports = globalThis.ILTouch;
