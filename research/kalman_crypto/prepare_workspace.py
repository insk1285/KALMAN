from pathlib import Path
import argparse,csv,hashlib,shutil

ROOT=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stage(src,dst):
    if dst.exists():
        if sha(src)!=sha(dst):raise ValueError(f'Existing workspace file differs: {dst}; use a fresh workspace')
        return
    shutil.copyfile(src,dst)
def main():
    p=argparse.ArgumentParser(description='Stage isolated offline crypto research workspace; no network.')
    p.add_argument('--workdir',type=Path,default=ROOT/'.work')
    p.add_argument('--data-dir',type=Path,help='Directory holding existing public candle CSVs; verify manifest before copy.')
    p.add_argument('--require-all-data',action='store_true')
    a=p.parse_args();w=a.workdir.resolve();w.mkdir(parents=True,exist_ok=True)
    for d in ('scripts','models','evidence'):
        for f in (ROOT/d).iterdir():
            if f.is_file():stage(f,w/f.name)
    copied=missing=0
    if a.data_dir:
        with (ROOT/'docs/data_manifest.csv').open(newline='',encoding='utf8') as f:
            for r in csv.DictReader(f):
                src=a.data_dir/r['filename']
                if not src.is_file():
                    missing+=1;continue
                if sha(src)!=r['sha256']:raise ValueError(f'Data hash mismatch: {src}')
                stage(src,w/src.name);copied+=1
        if a.require_all_data and missing:raise ValueError(f'{missing} manifested files missing')
    print(f'WORKSPACE {w}; verified raw data copied={copied}; missing={missing}')
if __name__=='__main__':main()
