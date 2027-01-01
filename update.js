const { spawnSync } = require("child_process")
const upstream = spawnSync("git", ["rev-parse", "--verify", "@{upstream}"], { cwd: __dirname })
module.exports = {
  run: [
    ...(upstream.status === 0 ? [{
      method: "shell.run",
      params: { message: "git pull --ff-only" }
    }] : []),
    { method: "script.start", params: { uri: "install.js" } }
  ]
}
