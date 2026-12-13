# Run only known synthetic tests in the staged workspace. No downloads or live APIs.
import argparse,importlib,os,sys
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument('--workdir',type=Path,required=True);a=p.parse_args()
    w=a.workdir.resolve();os.environ['KALMAN_CRYPTO_WORKDIR']=str(w);os.chdir(w);sys.path.insert(0,str(w))
    for name in ('grid_crash_context','grid_g101','grid_g105_g106','grid_g113','grid_g119','grid_g125','grid_g131'):
        m=importlib.import_module(name);m.tests();print('PASS',name)
    print('OFFLINE_SMOKE_PASS 7/7')
if __name__=='__main__':main()
