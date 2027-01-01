import json
from pathlib import Path
import sys

import torch

device = {"available": False}
if torch.cuda.is_available():
    try:
        if torch.ones(1, device="cuda").item() == 1:
            device = dict(available=True, name=torch.cuda.get_device_name(),
                          capability=torch.cuda.get_device_capability(), cuda=torch.version.cuda)
    except RuntimeError as exc:
        print(f"CUDA check failed: {exc}")
print(device)
Path(sys.prefix, "device.json").write_text(json.dumps(device))
