import time, random
from net.relay import Relay
from net.session import NetSession
P={"n":4,"mode":"single","obs_time":1.0,"strict":False,"reaction":2.0}
code="".join(random.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
print("code",code)
host=NetSession.host(P,code,nick="房主"); guest=NetSession.join(P,code,nick="客人")
def wait(cond, timeout=15):
    end=time.time()+timeout
    while time.time()<end:
        host.poll(); guest.poll()
        if cond(): return True
        time.sleep(0.03)
    return False
print("join",wait(lambda: len(host.members)==2 and len(guest.members)==2))
host.invite(guest.my_mid); wait(lambda: bool(guest.incoming_invites))
guest.accept_invite(guest.incoming_invites[0]["id"]); wait(lambda: host.match_id is not None and guest.match_id is not None)
guest.submit_profile(P); wait(lambda: host.peer_profile is not None)
host.submit_profile(P,start=True); wait(lambda: host.phase=="rps" and guest.phase=="rps")
host.choose_rps("rock"); guest.choose_rps("scissors"); wait(lambda: host.rps_winner is not None and guest.rps_winner is not None)
host.request_round_start()
print("round_go",wait(lambda: guest.round_go==1), host.round_go, guest.round_go)
host.close(); guest.close()
