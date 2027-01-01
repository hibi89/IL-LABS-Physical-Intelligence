for (const name of [
  "settings",
  "physics",
  "reader",
  "io",
  "study",
  "analysis",
  "archive",
  "measure",
  "retest","windows",
])
  require("./" + name + ".js");
module.exports = globalThis.ILTouch;
