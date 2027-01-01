module.exports = {
  version: "7.0",
  ...require("./pinokio.json"),
  menu: async (kernel, info) => {
    const item = (text, href, icon, primary = false) => ({
      text, href, icon: "fa-solid fa-" + icon, default: primary
    })
    for (const action of ["update", "reset", "install"]) {
      if (info.running(action + ".js")) return [item(action, action + ".js", "terminal", true)]
    }
    if (info.running("start.js")) {
      const url = info.local("start.js")?.url
      return [
        ...(url ? [item("Open Web UI", url, "rocket", true)] : []),
        item("Terminal", "start.js", "terminal", !url),
        item("Outputs", "app/outputs", "folder")
      ]
    }
    if (!info.exists("app/env/ready")) return [item("Install", "install.js", "plug", true)]
    return [item("Start", "start.js", "play", true), item("Update", "update.js", "rotate"),
      item("Reset dependencies", "reset.js", "trash")]
  }
}
