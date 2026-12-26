"""TEST server only: rise.py. python risetry.py SECONDS staged|nether|both : staged: a block of netherrack in the overworld with lava, hollows, gravel and soul sand put in where the way goes; nether: real Nether rock behind portals that are there."""
import sys
HERE=__import__('os').path.dirname(__import__('os').path.abspath(__file__)); src=open(HERE+'/trip4.py').read(); exec(src[:src.index('for i in [9,0,1')])     # (trip4.py: the helpers q, say, con, S, quick, flat, high, kitbox, IRON for the test server; not in this commit)
import rise as RI
FL='{display:{Name:"Flint Pickaxe"},InfiTool:{Head:3,RenderHead:3,Handle:0,RenderHandle:0,Accessory:0,RenderAccessory:0,BaseDurability:171,TotalDurability:171,Damage:0,MiningSpeed:525,HarvestLevel:1,Attack:2,Modifiers:0,Broken:0b}}'
BR=IRON.replace('{InfiTool','{display:{Name:"Bronze Pickaxe"},InfiTool',1)
def picks(n,at):
    con('clear '+n); time.sleep(1.5)
    for t in(FL,BR)*2:
        have=[i.get('label') for i in S(n)['inventory']]
        if ('Flint Pickaxe' if t is FL else 'Bronze Pickaxe') in have: continue
        kitbox.box(con,at,t,1); r=q('fetch',name=n,near=list(at),take=[{'what':'TConstruct:pickaxe','count':len([h for h in have if 'ickaxe' in h])+1}],wait=30)
    con('give %s minecraft:cobblestone 64'%n,'give %s minecraft:cooked_beef 8'%n,'give %s minecraft:torch 16'%n); time.sleep(1.5); say('kit',n,[(i.get('label'),i['count']) for i in S(n)['inventory']]); con('setblock %d %d %d minecraft:air'%tuple(at))
OKS=[]
def note(title,r,want=None):
    good=r['ok'] and (want is None or want in str(r['why'])); OKS.append((title,good,r['why'],r['steps'])); r.pop('seen') if len(str(r.get('seen')))>400 else None; say('RUN',title,'CLEAN' if good else 'NOT CLEAN',r)
def staged():
    x,y,z=95000,4,0; W=RI.way((x,y,z),[(1,0,1,8),(1,0,0,9)]); box=[(a,b,c) for a in range(x+1,x+21) for b in range(y-1,y+15) for c in range(z-4,z+5)]
    con('tp %s %.1f 6 %.1f'%(A,x-2,z+.5)); time.sleep(6)
    def mass(put):
        P=dict(put); 
        for n,dx in((A,-1.5),(B,-3.5)): con('tp %s %.1f 4.2 %.1f'%(n,x+dx,z+.5))
        time.sleep(1); c=['setblock %d %d %d %s'%(*k,'minecraft:netherrack') for k in box]
        for i in range(0,len(c),600): quick(*c[i:i+600]); time.sleep(1.5)
        time.sleep(3); quick(*['setblock %d %d %d %s'%(*k,v) for k,v in P.items()]); time.sleep(5)
    g=lambda i,j,k:(x+i,y+j,z+k); AIR,LAV,GR,SO='minecraft:air','minecraft:lava','minecraft:gravel','minecraft:soul_sand'
    big=lambda a,b,c:{g(i,j,k):AIR for i in a for j in b for k in c}
    CASES=[('plain',{}, 'all of it'),('lava beside the stair',{g(5,6,1):LAV},'lava'),('lava over the head',{g(4,7,0):LAV},'lava'),('no floor, a cave under the level part',big(range(11,15),range(2,8),range(-2,3)),'open space'),
           ('no floor, a small hollow',{g(11,7,0):AIR},'all of it'),('gravel over it, soul sand and gravel under it',{**{g(10,j,0):GR for j in(10,11,12)},g(12,7,0):SO,g(14,7,0):GR},'all of it'),('a cave ahead',big(range(12,16),range(8,12),range(-2,3)),'open space'),('lava under the floor',{g(12,6,0):LAV},None)]
    for n in(A,B): picks(n,(x-3,4,z+2))
    for title,put,want in CASES:
        if time.time()-t0>int(sys.argv[1]): say('time is up'); return
        try:
            mass(put); con('give %s minecraft:cobblestone 32'%A); time.sleep(1); q('goto',name=A,to=[x+.5,4,z+.5],range=.3,wait=20); q('goto',name=B,to=[x-1.5,4,z+.5],range=.3,wait=20); N.box(A,8,8); note(title,RI.Dig(A,W,B,400).run(),want)
        except Exception: traceback.print_exc()
PL=[(9378,59,-315),(9619,54,-5),(10374,54,-1),(11131,56,-7),(9121,80,-622),(10634,77,-626)]
def nether():
    for p in(8,0,6,10,2,1,3,4,5,7,9):
        if time.time()-t0>int(sys.argv[1]): say('time is up'); return
        try:
            x,z=73039+2000*p,-5000+2500*(p%3); flat(x,z); at=high(x,z); con('tp %s %.1f 64.2 %.1f'%(B,x+2.5,z+.5)); time.sleep(2)
            for n in(A,B): picks(n,(x-2,64,z-1))
            r=[N.through(n,at) for n in(A,B)]
            if any(S(n)['dimension']!=-1 for n in(A,B)): say('not both in the Nether',p,[str(e.get('error'))[:100] for e in r]); continue
            for n in(A,B):
                for a in(0,90,180,270): q('look',name=n,yaw=a,pitch=0); time.sleep(.55)
            G,L,F=N.box(A,20,8); BB=N.bucketed(L); c=N.start(G,N.cell(A)); D=N.flood(G,BB,N.bucketed(F),c,3.0,0); best=None
            for k in D:
                for d in N.DIRS:
                    if N.gap(k,BB)<3 or N.soul(G,k): continue
                    rk=[(k[0]+d[0]*(i+1),k[1]+1+i,k[2]+d[1]*(i+1)) for i in range(3)]
                    if G.get((k[0]-d[0],k[1],k[2]-d[1]))=='air' and all(G.get(a)!='air' and not RI.wet(G.get(a)) for a in rk) and any(w in str(G.get(rk[0])) for w in('netherrack','soul')) and not any('portal' in str(G.get((k[0]+a,k[1]+h,k[2]+b))) for a in(-2,-1,0,1,2) for b in(-2,-1,0,1,2) for h in(0,1)) and (best is None or D[k][0]<best[0]): best=(D[k][0],k,d)
            if not best: say('PLACE',p,'no rock wall in reach'); [N.home(n,None) if False else N.through(n,q('find',name=n,what=PORTAL,radius=40,limit=1)['nearest'][0]['at']) for n in(A,B)]; continue
            _,k,d=best; say('PLACE',p,'from',k,'to',d,'lava %.1f'%N.gap(k,BB),[N.legs(n,lambda m,t=t:math.dist(m,k)<=t,'wall')[0] for n,t in((A,0),(B,2.3))])
            if N.cell(A)!=k: say('not at the wall'); continue
            e=(-d[1],d[0]); W=RI.way(k,[(d[0],d[1],1,12),(e[0],e[1],1,3),(e[0],e[1],0,15)]); r=RI.Dig(A,W,B,600).run(); note('nether %d'%p,r)
            for n in(B,A): h=q('find',name=n,what=PORTAL,radius=48,limit=1).get('nearest',[]); say('   home',n,N.legs(n,lambda m:math.dist(m,h[0]['at'])<=2.5,'home')[0],N.through(n,h[0]['at']).get('ok'),S(n)['health'])
        except Exception: traceback.print_exc()
w=sys.argv[2]
if w in('staged','both'): staged()
if w in('nether','both'): nether()
for o in OKS: say(o)
say('done',sum(o[1] for o in OKS),'of',len(OKS))
