import csv,glob,statistics as st
r=[x for f in glob.glob('grid_pool_*_partial.csv') for x in csv.DictReader(open(f))]
print('N',len(r))
for p in sorted(set(x['period'] for x in r)):
    print('PERIOD',p)
    for x in r:
        if x['period']==p and x['slots']=='24' and x['gap']=='0.015' and x['fee']=='0.0005' and x['mode']=='pair_clean':
            print(x['n'],x['style'],*[round(float(x[k]),5) for k in ['liq_ret','mdd','cycles','buy_turnover','avg_inventory','peak_cost','ending_cost','unfunded_avg']])
    a=[x for x in r if x['period']==p and x['mode']=='pair_clean' and x['fee']=='0.0005']
    ix={(x['n'],x['slots'],x['gap']):x for x in a if x['style']=='isolated'}
    for style in ['matched','distance','score']:
        b=[x for x in a if x['style']==style];ds=[float(x['liq_ret'])-float(ix[x['n'],x['slots'],x['gap']]['liq_ret']) for x in b]
        print('DIFF',style,len(ds),sum(z>1e-8 for z in ds),sum(z<-1e-8 for z in ds),round(st.mean(ds),6))

