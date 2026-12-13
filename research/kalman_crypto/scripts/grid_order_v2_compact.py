import csv,glob,statistics as s
r=[x for f in glob.glob('grid_order_v2_*_partial.csv') for x in csv.DictReader(open(f))]
print('N',len(r),'unique',len({(x['coin'],x['period'],x['gap'],x['mode'],x['gate']) for x in r}))
for p in sorted(set(x['period'] for x in r)):
    z=[x for x in r if x['period']==p]
    print('PERIOD',p,len(z),'COINS',sorted(set(x['coin'] for x in z)))
    for gap in ['0.01','0.015','0.02']:
        for mode,gate in [('plain',a) for a in ['none','trend','p72_q25','p7_q25','p7_q50','wait_q75']]+[('pair',a) for a in ['none','p7_q25','adaptive_age']]:
            v=[x for x in z if x['gap']==gap and x['mode']==mode and x['gate']==gate]
            if v:print(gap,mode,gate,len(v),*[round(s.mean(float(x[k]) for x in v),5) for k in ['liq_ret','mdd','cycles','aged_lots','ending_cost','blocked_pct']])
print('PNL',max(float(x['pnl_error']) for x in r))

