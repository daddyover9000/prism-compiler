#!/usr/bin/env python3
"""Matched v72/FTLC 0.5.9 benchmark; fresh process/output each trial, FTLC cache off."""
import argparse, hashlib, importlib.util, json, os, pathlib, resource, signal, statistics, subprocess, tempfile, time
P=pathlib.Path
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load_workloads():
 p=P(__file__).resolve().parent/'tests'/'benchmark_v71_vs_ftlc.py'
 spec=importlib.util.spec_from_file_location('gemini_workload',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m.WORKLOADS
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--ftlc',required=True);ap.add_argument('--prism',required=True);ap.add_argument('--out',required=True);ap.add_argument('--reps',type=int,default=5);a=ap.parse_args()
 if not 2<=a.reps<=20:raise SystemExit('reps must be 2–20')
 ft=P(a.ftlc).resolve();pr=P(a.prism).resolve();out=P(a.out);cases=load_workloads()
 cpu=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpu})
 def run(cmd,cwd):
  with tempfile.TemporaryFile() as so,tempfile.TemporaryFile() as se:
   t=time.perf_counter();p=subprocess.Popen([str(x) for x in cmd],cwd=cwd,stdout=so,stderr=se,start_new_session=True)
   while True:
    pid,st,ru=os.wait4(p.pid,os.WNOHANG)
    if pid:break
    if time.perf_counter()-t>30:os.killpg(p.pid,signal.SIGKILL);os.wait4(p.pid,0);raise RuntimeError('timeout')
    time.sleep(.00025)
   dt=(time.perf_counter()-t)*1000;p.returncode=os.waitstatus_to_exitcode(st)
   so.seek(0);se.seek(0)
   return dict(ms=dt,rc=p.returncode,stdout_sha=hashlib.sha256(so.read()).hexdigest(),stderr_sha=hashlib.sha256(se.read()).hexdigest())
 report=dict(cpu=next(x.split(':',1)[1].strip() for x in P('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name')),cpu_affinity=cpu,ftlc_sha=h(ft),prism_sha=h(pr),method='Fresh process/output for each alternating pair; explicit FTLC -j1 --cache=off, both -O1; first sample not kernel-cache cold; one CPU; every compile and every generated executable validated; timings include process startup',workloads={})
 with tempfile.TemporaryDirectory(prefix='prism_v72_bench_') as td:
  d=P(td)
  for name,src in cases.items():
   s=d/(name+'.c');s.write_text(src);records=[];want=None
   for i in range(a.reps+1):
    for tag in (['FTLC','Prism'] if i%2==0 else ['Prism','FTLC']):
     exe=d/(name+'-'+str(i)+'-'+tag)
     cmd=[ft,'-O1','-j1','--cache=off',s,'-o',exe] if tag=='FTLC' else [pr,'-O1',s,'-o',exe]
     r=run(cmd,d);assert r['rc']==0 and exe.is_file(),(name,tag,r)
     exe.chmod(0o700);e=run([exe],d)
     if tag=='FTLC' and want is None:want=e['rc']
     if want is None or e['rc']!=want:raise RuntimeError(f'output mismatch {name} {tag}: {e}')
     records.append(dict(compiler=tag,trial=i,compile=r,execute=e,output_bytes=exe.stat().st_size,output_sha=h(exe)))
   agg={}
   for tag in ['FTLC','Prism']:
    rr=[r for r in records if r['compiler']==tag];warm=rr[1:]
    agg[tag]=dict(first_compile_ms=rr[0]['compile']['ms'],warm_compile_median_ms=statistics.median(r['compile']['ms'] for r in warm),warm_compile_min_ms=min(r['compile']['ms'] for r in warm),warm_compile_max_ms=max(r['compile']['ms'] for r in warm),median_run_ms=statistics.median(r['execute']['ms'] for r in warm),output_bytes=rr[0]['output_bytes'])
   report['workloads'][name]=dict(source_bytes=s.stat().st_size,source_sha=h(s),exit_code=want,results=records,summary=agg)
   print(name, want, json.dumps(agg),flush=True)
 out.write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
