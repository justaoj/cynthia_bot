"""Run the existing unmodified-opponent harness with the actual named helper."""
import json,os,subprocess,sys
from pathlib import Path
from cynthia.eval.assistance_protocol import ROOT,digest
from cynthia.data.collect import atomic

def main():
 kind=os.environ['CYNTHIA_EVAL_HELPER'];proof=json.loads((ROOT/os.environ['CYNTHIA_HELPER_SPRT_PROOF']).read_text());assert proof['verified'] and proof['internal_gate_pass'] and proof['compute_verified']
 from scripts import benchmark_snow_child_v134 as base
 original=subprocess.Popen
 def launch(args,*pos,**kwargs):
  if isinstance(args,list) and 'cynthia.client.snow_main_v134' in args:
   args=list(args);args[args.index('cynthia.client.snow_main_v134')]='cynthia.client.assistance_main';args.extend(['--assistant',kind])
   out=Path(sys.argv[sys.argv.index('--output')+1]);out.mkdir(parents=True,exist_ok=True);atomic(out/'actual_helper_command.json',{'command':args,'assistant':kind})
  return original(args,*pos,**kwargs)
 subprocess.Popen=launch
 try:base.main()
 finally:
  subprocess.Popen=original
  out=Path(sys.argv[sys.argv.index('--output')+1]);path=out/'report.json'
  if path.exists():
   r=json.loads(path.read_text());r['candidate_command']=json.loads((out/'actual_helper_command.json').read_text())['command'] if (out/'actual_helper_command.json').exists() else None;r['actual_assistant']=kind;r['assistant_wrapper_sha256']=digest(Path(__file__));r['qualification_proof']=os.environ['CYNTHIA_HELPER_SPRT_PROOF'];atomic(path,r)
if __name__=='__main__':main()
