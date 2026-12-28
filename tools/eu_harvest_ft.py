import json, subprocess, os, sys, time, calendar
OUT=os.environ.get('EU_FT_DIR','data/eu/ft')
def call(q,page,size=100):
    open('/tmp/ftq.json','w').write(json.dumps(q))
    for a in range(4):
        p=subprocess.run(['curl','-s','--max-time','90','-X','POST',f'https://api.tech.ec.europa.eu/search-api/prod/rest/search?apiKey=SEDIA&text=***&pageSize={size}&pageNumber={page}','-F','query=@/tmp/ftq.json;type=application/json'],capture_output=True,text=True)
        try: return json.loads(p.stdout)
        except Exception: time.sleep(5)
    return {}
for y in range(2016,2027):
  for mth in range(1,13):
    fn=f'{OUT}/{y}_{mth:02d}.json'
    if os.path.exists(fn): continue
    last=calendar.monthrange(y,mth)[1]
    q={"bool":{"must":[{"terms":{"type":["0"]}},{"terms":{"language":["en"]}},{"range":{"es_SortDate":{"gte":f"{y}-{mth:02d}-01T00:00:00.000+0000","lte":f"{y}-{mth:02d}-{last}T23:59:59.000+0000"}}}]}}
    res=[];page=1
    while True:
        d=call(q,page)
        rs=d.get('results',[])
        res+= [dict(reference=r['reference'],summary=r.get('summary'),metadata=r['metadata']) for r in rs]
        tot=d.get('totalResults',0)
        if not rs or len(res)>=tot or page>=100: break
        page+=1
    json.dump(res,open(fn,'w'))
    print(y,mth,tot,len(res),flush=True)
