module.exports = {
  run: [{
    when: "{{gpu === 'nvidia' && (platform === 'win32' || platform === 'linux')}}",
    method: "shell.run",
    params: {
      venv: "{{args && args.venv ? args.venv : null}}",
      venv_python: "3.11",
      path: "{{args && args.path ? args.path : '.'}}",
      message: [
        "uv pip install torch==2.7.0+cu128 --extra-index-url https://download.pytorch.org/whl/cu128",
        "uv pip install bpy==4.5.18",
        "python gpu_check.py"
      ]
    },
    next: null
  }]
}
