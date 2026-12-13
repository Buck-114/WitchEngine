from net.relay import LoopbackHub
from net.session import NetSession
from net.ports import RemoteWitchPort, RemotePlayerPort
P={"n":4,"mode":"single","obs_time":1.0,"strict":False,"reaction":2.0}
hub=LoopbackHub()
host=NetSession.host(P,"LOOP",relay=hub.connect(),nick="房主")
guest=NetSession.join(P,"LOOP",relay=hub.connect(),nick="客人")
for _ in range(20): host.poll(); guest.poll()
host.invite(guest.my_mid)
for _ in range(5): host.poll(); guest.poll()
guest.accept_invite(guest.incoming_invites[0]["id"])
for _ in range(5): host.poll(); guest.poll()
print("phases",host.phase,guest.phase,"match",host.match_id,guest.match_id, "peers",host.match_peer,guest.my_mid)
pw=RemoteWitchPort(host,8,"single")
pp=RemotePlayerPort(guest,8)
print("send pick",pw.after_pick(3))
for _ in range(5): host.poll(); guest.poll()
print("recv pick",pp.first())
print("send arrays",pp.push_arrays([0,1,2,1,2,3,3,4,4],[0]*9))
for _ in range(5): host.poll(); guest.poll()
print("recv arrays",pw.after_pick(3))
