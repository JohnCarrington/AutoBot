import json,sys
for f in sys.argv[1:]:
    print('==',f)
    for t in json.load(open(f)):
        print(' ',t['idea_time'][5:16],t['strategy'][:20].ljust(20),t['direction'][:4],t['entry'],'|',(t['closed'] or '')[5:16],str(t['pips']).rjust(6),t['close_kind'],'| best',t['best'],'|',t['state'])
