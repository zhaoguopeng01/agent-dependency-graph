from pathlib import Path
import json,sys,subprocess
root=Path(__file__).resolve().parents[1]
py=[sys.executable,'-I','-B','-S'];token=[root.parents[1]/'论文实验线/离线接入_v4/.local/env/bin/python3','-I','-B']
for k in ('mechanism','footprint','comparison','repetition'):
 cmd=token if k=='repetition' else py
 o=subprocess.check_output([*cmd,'logs/'+k+'.py','6'],cwd=root)
 dest=root/'logs'/('repeat6.json' if k=='repetition' else k+'6.json')
 if not dest.exists():dest.write_bytes(o)
 else:assert dest.read_bytes()==o
subprocess.run([*py,'logs/report_table.py'],cwd=root,check=True)
print((root/'logs/计量与判读.md').read_text())
