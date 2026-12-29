# Reviewer test. Marks of 2 and 7.5 s fixed before running. Temp folder on the Mac; only reads ~/blood-study3.
import sys,os,json,subprocess,time
sys.dont_write_bytecode=True
R=os.path.expanduser('~/blood-study3')
import client as C, run_copy as RUN
bank=json.load(open(R+'/picked.json'))['q70']; sysp=open(R+'/shared.txt',encoding='utf-8').read()
B=[R+'/bin/llama-blood-server',R+'/models/8b.gguf','--port','{port}','--agents','8','--ctx','4096','--tail','1024','--no-think']
L=[R+'/llama/llama-server','-m',R+'/models/8b.gguf','--host','127.0.0.1','--port','{port}','-ngl','99','-np','8','--jinja','-ctk','f16','-ctv','f16','-cram','0']
SEP=L+['-c','32768']; SHA=L+['-c','12288','-fa','on','-cb','-kvu']
def busy():
    o=subprocess.run(['ps','-axo','pid,args'],capture_output=True,text=True).stdout
    return [l[:120] for l in o.splitlines() if any(k in l.split(' -')[0] for k in('llama-server','llama-blood','llama-bench','llama-cli','blood_cpp'))]
print('bank',len(bank),'load',os.getloadavg(),flush=True)
N=len(bank)//8
for name,cmd in [('shared',SHA),('blood',B),('separate',SEP),('blood-2',B)]:
    n=0
    while busy():
        time.sleep(10); n+=1
        if n>60: sys.exit('mac busy')
    time.sleep(8)
    srv=C.Server(cmd,name+'.log')
    try:
        for k in range(6):
            j=(4+k)%N; q=bank[j*8:j*8+8]
            r=[C.parse(x,128) for x in RUN.send_round(srv.port,sysp,[[[x,128]] for x in q],[0]*8)]
            t0=min(x['sent'] for x in r)
            f=[x['first']-t0 for x in r]; l=[x['last']-t0 for x in r]
            print(json.dumps(dict(arm=name,round=k,questions=j,loaded=k>0,first=[round(min(f),2),round(max(f),2)],finish=[round(min(l),3),round(max(l),3)],by2=sum(x<=2 for x in f),by7_5=sum(x<=7.5 for x in l),problems=[p for x in r for p in x['problems']],other=busy()[1:])),flush=True)
    finally:
        srv.close(); srv.check()
print('load',os.getloadavg())
