module.exports = {
  requires: { bundle: "ai" },
  run: [{
    method: "shell.run",
    params: {
      path: "app",
      venv: "env",
      venv_python: "3.11",
      message: [
        "npm ci --ignore-scripts --no-audit --no-fund",
        "uv pip install -r requirements.txt",
        "python build_fields.py",
        "python -c \"from importlib.metadata import version; print(version('infinigen'))\""
      ]
    }
  }, {
    method: "script.start",
    params: { uri: "torch.js", params: { path: "app", venv: "env/gpu" } }
  }, {
    method: "shell.run",
    params: {
      path: "app",
      venv: "env",
      message: [
        "python -c \"import waitress, flask, pathlib; pathlib.Path('env/ready').touch()\""
      ]
    }
  }]
}
