"""실시간 접속 모니터링: ESTABLISHED TCP 연결과 소유 프로세스. 포트표는 tray-config 정본."""
import json, subprocess
from pathlib import Path
def _known_ports():
    cfg=json.loads((Path(__file__).parent/"tray-config.json").read_text(encoding="utf-8-sig"))
    ports={22:"SSH", int(cfg.get("monitorPort") or 0):"silent-hub"}
    for s in cfg.get("services",[]):
        if s.get("port"): ports[int(s["port"])]=s.get("name","")
    return ports
def list_connections():
    known=_known_ports()
    out=subprocess.run(["netstat","-ano","-p","tcp"],capture_output=True,text=True,timeout=10).stdout
    rows=[]
    for line in out.splitlines():
        parts=line.split()
        if len(parts)<5 or parts[0]!="TCP" or parts[3]!="ESTABLISHED": continue
        local,remote,pid=parts[1],parts[2],parts[4]
        try: lport=int(local.rsplit(":",1)[1])
        except ValueError: continue
        rows.append({"local":local,"remote":remote,"pid":pid,"service":known.get(lport,"")})
    return rows
