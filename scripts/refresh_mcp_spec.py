"""Regenerate the public MCP contract from runtime tool declarations."""

import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from dotpikouf.mcp import public_contract

target = root/"docs"/"schemas"/"mcp-tools-1.0.json"
target.parent.mkdir(parents=True,exist_ok=True)
target.write_text(json.dumps(public_contract(),indent=2,ensure_ascii=False)+"\n","utf-8")
