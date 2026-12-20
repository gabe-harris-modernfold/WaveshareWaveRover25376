import hall, time, statistics, json, sys
p=hall.Pose("laminate")
def wall(p,n=4):
    v=[]
    for _ in range(n):
        z=p.tof(); v+=[z[r*8+c].x for r in (2,3,4) for c in range(2,6) if z[r*8+c] and z[r*8+c].kind=="wall"]
    return round(statistics.median(v),3) if len(v)>=8 else None
def run(rounds, kf=None, kb=None, b_m=0.5, face=None):
    log=[]
    try:
        p.gyro(); p.th=0
        if face: p.turn(face)
        s0=wall(p); print("facing wall at", s0, "m")
        assert s0 is not None and 0.20<s0<1.4, "need a wall 0.3-1.4 m ahead"
        kf = kf or hall.ts.CREEP_REAL_MS; kb = kb or kf*1.06
        for i in range(rounds):
            p.SPEED=kf; p.BACK_K=kb/kf
            th0=p.th; a=wall(p)
            if a is None or a+b_m>2.2: print("wall lost / too far"); break
            b,_=p.move(b_m,-1); m=wall(p)
            f,why=p.move(b_m,1,stop_m=0.33); e=wall(p)
            row=dict(round=i+1, assumed=(round(kf,3),round(kb,3)), start=a, mid=m, end=e, counted_back=round(b,3), counted_fwd=round(f,3),
                     seen_back=None if None in (a,m) else round(m-a,3), seen_fwd=None if None in (m,e) else round(m-e,3), why=why,
                     end_miss=None if None in (a,e) else round(e-a,3), heading=round(p.th-th0,1))
            print(json.dumps(row)); log.append(row)
            clean = abs(row["heading"]) < 6 and row["seen_back"] and row["seen_fwd"] and row["seen_back"] > 0.25 and row["seen_fwd"] > 0.25 and b > 0.3 and f > 0.3 and row["why"] == "DISTANCE"
            if clean:
                # the counted distance is speed x time, so the speed the wall implies is the assumed one scaled by seen/counted (halfway)
                kb=kb*(row["seen_back"]/b)**0.5; kf=kf*(row["seen_fwd"]/f)**0.5
            else:
                print("   (round not used: heading off or the wall moved)")
    finally:
        hall.stop()
    return log,kf,kb
if __name__=="__main__":
    log,kf,kb=run(int(sys.argv[1]), kf=float(sys.argv[2]) if len(sys.argv)>2 else None, kb=float(sys.argv[3]) if len(sys.argv)>3 else None)
    json.dump(log,open("rounds_wall.json","w")); print("tuned speeds fwd %.3f back %.3f m/s"%(kf,kb))
