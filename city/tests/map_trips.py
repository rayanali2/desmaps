"""Click through trips on the finished map and check each route.

    ../qa/bin/python -m city.tests.map_trips [URL or ""] [name] [screenshot folder] [--short]

Without a URL it loads city/dist/graph-state.json. Stop other work first, since
the times depend on a free processor.
"""
import sys,json,math,time
sys.path.insert(0,'.')
from playwright.sync_api import sync_playwright
from city.tests.solver import City
url=sys.argv[1] if len(sys.argv)>1 else None; tag=sys.argv[2] if len(sys.argv)>2 else 'local'
S=sys.argv[3] if len(sys.argv)>3 else '.'
C=City(); xy={C.new[v]:divmod(C.point[v],10**5) for v in range(C.n)}
near=lambda f:min(xy,key=f)
sw=near(lambda v:xy[v][0]+xy[v][1]); ne=near(lambda v:-xy[v][0]-xy[v][1]); nw=near(lambda v:xy[v][0]-xy[v][1])
st=json.load(open('city/dist/graph-state.json')); st=st.get('state',st)
with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome'); g=b.new_page(viewport={'width':1440,'height':900}); t=time.time()
    g.goto(url or 'https://www.desmos.com/calculator',wait_until='domcontentloaded'); g.wait_for_function('window.Calc')
    if not url: g.evaluate('s=>Calc.setState(s)',st)
    g.wait_for_timeout(1500); g.locator('[aria-label="Hide Expression List"]').first.click(); g.wait_for_timeout(4000)
    print('title',g.title(),'signed out',g.get_by_text('Log In').count()>0)
    g.evaluate("()=>{window.H={};for(const [k,l] of [['s','s'],['g','g'],['p','p'],['l','l_{0}'],['r','r'],['b','b'],['z','z'],['c','c_{x}']])H[k]=Calc.HelperExpression({latex:l});H.R=Calc.HelperExpression({latex:'R'})}"); g.wait_for_timeout(500)
    rd=lambda:g.evaluate("()=>Object.fromEntries(Object.entries(H).map(([k,e])=>[k,e.numericValue]))")
    def run(name):
        t=time.time(); g.mouse.click(1042,791); seen=False
        while time.time()-t<40:
            w=rd(); seen=seen or w['r']==1
            if seen and w['r']==0 and w['p']>5: break
            g.wait_for_timeout(50)
        dt=time.time()-t; g.wait_for_timeout(300); R=g.evaluate("()=>Array.from(H.R.listValue||[])")
        e=C.check_route(int(w['s']),int(w['g']),R,int(w['l']),C.link_from_code(int(w['b'])) if w['b'] else None)
        print(name,round(w['l']/10000,2),'km',round(dt,1),'s','OK' if not e and w['p']==6 else ('BAD',w,e),flush=True)
    run('preset'); g.screenshot(path=f'{S}/{tag}-route.png')
    g.mouse.click(1228,791); g.wait_for_timeout(900); print('closed',rd()['b']>0)
    run('reroute'); g.screenshot(path=f'{S}/{tag}-reroute.png')
    g.mouse.click(1283,532); g.wait_for_timeout(1200); z=rd()['z']; g.mouse.click(1305,687); g.wait_for_timeout(900); print('zoom',z,'centre',rd()['c'])
    v="()=>JSON.stringify(Calc.graphpaperBounds.mathCoordinates)"; q=g.evaluate(v); g.mouse.move(700,450); g.mouse.wheel(0,-400); g.mouse.down(); g.mouse.move(600,350,steps=4); g.mouse.up(); g.wait_for_timeout(400); print('view stays put',q==g.evaluate(v))
    g.screenshot(path=f'{S}/{tag}-zoomed.png')
    for n,s,e in ([] if '--short' in sys.argv else [('SW to NE corner',sw,ne),('NW to SE-ish',nw,45802),('near',25174,25160)]):
        ids=g.evaluate("()=>Calc.getState().expressions.list.filter(e=>/^[sgb]=\\d+$/.test(e.latex||'')).map(e=>[e.id,e.latex[0]])")
        val={'s':s,'g':e,'b':0}; g.evaluate("a=>Calc.setExpressions(a)",[dict(id=i,latex=f'{k}={val[k]}') for i,k in ids]); g.wait_for_timeout(400)
        g.mouse.click(897,791); g.wait_for_timeout(500); run(n)
    b.close()
