# Untimed-study reviewer probe. Runs in a temp folder on the Mac. Reads engines, models and prompts from ~/blood-study3 and writes nothing there.
import sys,os,json,subprocess,time,statistics as S
sys.dont_write_bytecode=True
R=os.path.expanduser('~/blood-study3')
import client as C, run_copy as RUN
bank=json.load(open(R+'/picked.json'))['q70']; sysp=open(R+'/shared.txt',encoding='utf-8').read()
B=[R+'/bin/llama-blood-server',R+'/models/8b.gguf','--port','{port}','--agents','8','--ctx','4096','--tail','1024','--no-think']
L=[R+'/llama/llama-server','-m',R+'/models/8b.gguf','--host','127.0.0.1','--port','{port}','-ngl','99','-np','8','--jinja','-ctk','f16','-ctv','f16','-cram','0']
SEP=L+['-c','32768']; SHA=L+['-c','12288','-fa','on','-cb','-kvu']
G=lambda ms:[ms/1000*i for i in range(8)]
RS=[G(0),G(0),G(10),G(0),G(10),G(0),G(10),G(10),G(10)]
JOBS=[('blood',B,RS),('separate',SEP,RS),('shared',SHA,RS),('separate-2',SEP,RS),('blood-2',B,RS)]
def busy():
    o=subprocess.run(['ps','-axo','pid,args'],capture_output=True,text=True).stdout
    return [l[:120] for l in o.splitlines() if any(k in l.split(' -')[0] for k in('llama-server','llama-blood','llama-bench','llama-cli','blood_cpp'))]
rows=[]
for name,cmd,rs in JOBS:
    n=0
    while busy():
        time.sleep(10); n+=1
        if n>90: sys.exit('mac busy')
    time.sleep(8)
    srv=C.Server(cmd,name+'.log')
    try:
        for k,off in enumerate(rs):
            q=bank[(k*8)%88:(k*8)%88+8]
            raw=RUN.send_round(srv.port,sysp,[[[x,128]] for x in q],off)
            r=[C.parse(x,128) for x in raw]; t0=min(x['sent'] for x in r); el=max(x['last'] for x in r)-t0
            d=dict(arm=name,round=k,gap_ms=round(off[1]*1000),tok_s=sum(x['tokens'] for x in r)/el,elapsed=el,sent=[round((x['sent']-t0)*1000,2) for x in r],first=[round(x['first']-x['sent'],2) for x in r],problems=[p for x in r for p in x['problems']],other=busy()[1:])
            rows.append(d); print(json.dumps(d),flush=True)
    finally:
        srv.close(); srv.check()
