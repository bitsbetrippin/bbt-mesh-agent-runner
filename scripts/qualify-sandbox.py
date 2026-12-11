"""Physical CPU acceptance tests; no model or GPU is used."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from localagents.agent_kit.sandbox import Sandbox


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image',required=True)
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    box=Sandbox(a.output/'workspace',a.image)
    checks=[]
    checks.append(box.run('''import os, pathlib, socket, json
assert os.getuid()==65534
assert not pathlib.Path('/var/run/docker.sock').exists()
assert not pathlib.Path('/dev/nvidia0').exists()
assert 'HF_TOKEN' not in os.environ and 'AWS_ACCESS_KEY_ID' not in os.environ
try:
 pathlib.Path('/forbidden').write_text('no')
 raise AssertionError('root filesystem writable')
except PermissionError: pass
except OSError as e: assert e.errno == 30
s=socket.socket(); s.settimeout(1)
try:
 s.connect(('1.1.1.1',443)); raise AssertionError('network reachable')
except OSError: pass
finally: s.close()
pathlib.Path('persistent.txt').write_text('retained')
print(json.dumps({'uid':os.getuid(),'network':'isolated','root':'read-only','gpu':'absent'}))
'''))
    checks.append(box.run('''from pathlib import Path
import subprocess, json
assert Path('persistent.txt').read_text()=='retained'
from docx import Document
from reportlab.pdfgen import canvas
from pypdf import PdfReader
from openpyxl import Workbook, load_workbook
from sympy import Rational
import matplotlib; matplotlib.use('Agg')
from matplotlib import pyplot as plt
d=Document(); d.add_heading('BBT Toolbox Check',0); d.add_paragraph('Verified energy: 0.905 kWh.'); d.save('smoke.docx')
c=canvas.Canvas('smoke.pdf'); c.drawString(70,750,'Verified energy: 0.905 kWh.'); c.save()
w=Workbook(); w.active.append(['kWh',.905]); w.save('smoke.xlsx')
assert load_workbook('smoke.xlsx',data_only=True).active['B1'].value==.905
assert Rational(54300,60000)==Rational(181,200)
plt.bar(['A','B','C'],[.085,.26,.56]); plt.ylabel('Energy (kWh)'); plt.savefig('smoke.png'); plt.close()
Path('rendered').mkdir()
r=subprocess.run(['libreoffice','-env:UserInstallation=file:///tmp/bbt-lo','--headless','--convert-to','pdf','--outdir','rendered','smoke.docx'],capture_output=True,text=True,timeout=40)
assert r.returncode==0 and Path('rendered/smoke.pdf').exists(),r.stdout+r.stderr
for filename in ['smoke.pdf','rendered/smoke.pdf']:
 reader=PdfReader(filename); assert len(reader.pages)==1 and '.905' in reader.pages[0].extract_text()
 subprocess.run(['pdftoppm','-scale-to','900','-png',filename,filename.replace('.pdf','-preview')],check=True,timeout=15)
print(json.dumps({'files':len(list(Path('.').rglob('*'))),'docx_pdf_render':'passed','math':'passed','spreadsheet':'passed'}))
'''))
    timed_out=False
    try:
        box.run("import subprocess,time; subprocess.Popen(['sleep','600']); time.sleep(600)",timeout=2)
    except TimeoutError:
        timed_out=True
    result={'schema':'bbt.sandbox-check.v1','image':a.image,'checks':checks,'timeout_cleanup':timed_out,
            'receipts':box.receipts,'artifacts':box.files()}
    result['passed']=all(c['exit_code']==0 for c in checks) and timed_out and all(r.get('released') for r in box.receipts)
    (a.output/'report.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({'passed':result['passed'],'checks':checks,'timeout_cleanup':timed_out}))
    return 0 if result['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
