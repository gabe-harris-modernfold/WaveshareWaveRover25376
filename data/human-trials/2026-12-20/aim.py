import hall, wallrounds as w, statistics
def aim(p, step=30, lo=0.35, hi=1.4):
    """Scan 360 in steps, then turn to the heading whose wall ahead is nearest (within lo..hi) and as flat as the cells allow."""
    p.gyro(); p.th=0; res=[]
    for i in range(360//step):
        r=w.wall(p,2); res.append((round(p.th),r)); p.turn(step)
    ok=[(a,r) for a,r in res if r and lo<r<hi]
    print("scan:", " ".join(f"{a}:{r}" for a,r in res))
    if not ok: return None
    a,r=min(ok,key=lambda t:t[1])
    p.turn(a-p.th if abs(a-p.th)<180 else (a-p.th)%360-360 if (a-p.th)%360>180 else (a-p.th)%360)
    return a,r
if __name__=="__main__":
    p=w.p
    try: print(aim(p), w.wall(p))
    finally: hall.stop()
