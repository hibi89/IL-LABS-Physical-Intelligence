for (const name of ["settings", "physics", "reader", "io", "study", "analysis"])
  require("./" + name + ".js");
module.exports = globalThis.Touch;
