"""whole.py REPO AGENTS SEED OUT [WHEN]: the route thread's run (nbnew.json) of a checkout, with idle hands and the plan's words for them"""
import sys,json,tempfile,time,random,collections,pickle
repo,bodies,seed,out=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]),sys.argv[4]; when=sys.argv[5] if len(sys.argv)>5 else 'steam_turbine'
sys.path.insert(0,repo+'/tests')
import pretend_route as p
import os; path='/tmp/w/%s.json'%os.environ.get('ROUTE','nbnew'); d=json.load(open(path)); T0=time.time()
LV={m['id'] for m in json.load(open('/tmp/nb2/brain/route/lv.json'))['milestones']}
fake=p.RouteWorld(bodies,d); fake.stations=set(fake.stations)|{'twilight'}
R=random.Random(seed)
items=sorted({g['item'] for f in ('nbbase','nbnew') for g in json.load(open(f'/tmp/w/{f}.json'))['gather']})
fac={i:(R.uniform(.6,1.5),R.uniform(.5,2)) for i in items}
for what,n in ((fake.each,0),(fake.find,1)):
    for k in list(what):
        f=next((v for i,v in fac.items() if i==k or fake.kind(i)==k),None)
        if f and seed: what[k]*=f[n]
idle=collections.Counter(); why=collections.defaultdict(collections.Counter)
with tempfile.TemporaryDirectory() as tmp:
    world=p.World(tmp)
    world.change(lambda c:c.update(base=p.BASE,extras=4,machines={"furnace":{"at":[]}},routes=[repo+'/brain/route/start.json',path],gather=[{"item":"TConstruct:blankPattern@0","seconds":5}]))
    sched=fake.sched=p.Scheduler(fake,world,runner=fake,clock=fake.clock,log=lambda *a:None)
    def post(ids):
        for t in (*p.TEAMS,'building'):
            mine=[i for i in ids if (i in p.TEAMS[t] if t in p.TEAMS else not any(i in x for x in p.TEAMS.values()))]
            if mine: p.milestones(p.Scheduler(fake,world,clock=fake.clock,log=lambda *a:None),d,fake.kind,t,mine)
    every=[m['id'] for m in d['milestones']]
    first=lambda i:when=='start' or i in LV or i in('stock_7_8','stock_9_12')
    post([i for i in every if first(i)]); later=[i for i in every if not first(i)]
    reached={}; said=None; looked=0; rounds=0; snap=[]; plans=0
    while set(every)-set(reached):
        fake.now+=15; fake.work(); fake.answer()
        now=(fake.asked["job"],sum(p.data(j).get("ready",0)<=fake.do_time()["tick"] for j in fake.all.values() if j["status"]=="open"))
        if now!=said or fake.now-looked>=30:
            sched.tick(); rounds+=1; said,looked=(fake.asked["job"],now[1]),fake.now
        mn=(fake.now-fake.begun)/60
        if "distillery" in reached and "coke_ovens_4_12" in reached and mn-max(reached["distillery"],reached["coke_ovens_4_12"])>55:
            for j in list(fake.all.values()):
                if p.data(j).get("milestone")=="lubricant" and j["status"] in ("open","taken","blocked"): fake("job",id=j["id"],status="done",note="released")
        import os
        if os.environ.get('PEEK') and mn>=float(os.environ['PEEK']):
            pl=sched.tick(); by={j['id']:p.data(j).get('milestone') or j['goal'][:20] for j in fake.all.values()}
            rows=[(r,sched.book.kinds.labels.get(next(iter(s.recipe.out)),next(iter(s.recipe.out))),s.recipe.at,n,[by.get(w,w) for w in ws][:5]) for s in pl.steps.values() for r,n,ws in s.slices(600) if s.recipe.at in('gather',) ]
            for r in sorted(rows,key=lambda r:-r[0])[:60]: print(round(r[0]/60),*r[1:])
            print({by[k]:(round(v/60),round(pl.prio[k]/60)) for k,v in pl.base.items() if k in by}); break
        idle[int(mn//10)]+=(bodies-len(fake.runs))/40/bodies
        for m in world.config()["reached"]:
            if m not in reached: reached[m]=mn; print('  ',round(mn),m,round(time.time()-T0),flush=True)
        if later and when in reached: post(later); later=[]
        if mn>20*60 or len(set(every)-set(reached))==1 and 'lubricant' not in reached and mn-max(reached.values())>5: break
r=lambda k:round(reached.get(k,9999))
print('RESULT',repo,bodies,seed,when,{k:r(k) for k in('blast_furnace_1','steam_turbine','assembler','electric_blast_furnace')},'mv',max(r(k) for k in('mv_turbine','mv_electrolyzer','mv_extruder')),'left',sorted(set(every)-set(reached)),'rounds',rounds,'asked',sum(fake.asked.values()),'per round %.2f'%(sum(fake.asked.values())/rounds),dict(fake.asked),'failed',sum(l[2]=='FAILED' for l in fake.log),'cpu',round(time.time()-T0))
print('idle % per 10 min:',' '.join('%d'%(100*idle[q]) for q in range(max(idle)+1)))
pickle.dump({'reached':reached,'begun':fake.begun,'burn':dict(fake.burn),'busy':dict(fake.busy),'stand':dict(fake.stand),'idle':dict(idle),'trace':[(t,k,b,g,[p.data(fake.all[i]).get('milestone') or fake.all[i]['goal'][:40] for i in f if i in fake.all],r) for t,k,b,g,f,r in fake.trace]},open(out+'.pkl','wb'))
