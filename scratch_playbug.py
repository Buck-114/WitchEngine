import os
os.environ.setdefault("SDL_VIDEODRIVER","dummy")
import pygame
pygame.init(); screen=pygame.display.set_mode((1440,900))
from game import app as app_module
from net.relay import LoopbackHub
from net.session import NetSession
P={"n":4,"mode":"single","obs_time":1.0,"strict":False,"reaction":2.0}
hub=LoopbackHub()
host=NetSession.host(P,"LOOP",relay=hub.connect(),nick="房主")
guest=NetSession.join(P,"LOOP",relay=hub.connect(),nick="客人")
def pump(n=1):
    for _ in range(n): host.poll(); guest.poll()
pump(20)
a1=app_module.App(screen=screen); a1.net=host; a1._attach_chat(); a1._show_room()
a2=app_module.App(screen=screen); a2.net=guest; a2._attach_chat(); a2._show_room()
host.invite(guest.my_mid); pump(5)
guest.accept_invite(guest.incoming_invites[0]["id"]); pump(5)
for _ in range(5): a1._update(1/60); a2._update(1/60); pump()
guest.submit_profile(P); pump(5); a1._update(1/60)
a1._confirm_net_profile()
for _ in range(5): a1._update(1/60); a2._update(1/60); pump()
a1.net.choose_rps("paper"); a2.net.choose_rps("scissors")
for _ in range(10): a1.rps.update(1/60); a2.rps.update(1/60); pump()
for _ in range(500): a1.rps.update(1/60); a2.rps.update(1/60); pump()
for _ in range(3): a1._update(1/60); a2._update(1/60); pump()
print("scenes",a1.scene,a2.scene,"sides",host.my_side(),guest.my_side())
print("phases",host.phase,guest.phase)
if a1.scene=="witch":
    w=a1.witch
    print("witch phase",w.phase,"game phase",w.game.phase,"msg",w.message)
if a2.scene=="standard":
    s=a2.standard
    print("std phase",s.phase,"game phase",s.game.phase,"waiting",s.waiting_pos,s.waiting_second)
# drive some frames
for i in range(60):
    a1._update(1/60); a2._update(1/60); pump()
    if i in (0,10,30,59):
        print("frame",i,"witch",a1.witch.phase,a1.witch.message,"std",a2.standard.phase,a2.standard.game.phase)
# if player can pick, click a matching pair
if a2.scene=="standard" and a2.standard.game.phase in ("first","second"):
    values=a1.witch.game.card_values()
    print("witch values",values)
    seen={}
    pair=None
    for pos in range(1,len(values)):
        if values[pos]<0: continue
        v=values[pos]
        if v in seen: pair=(seen[v],pos); break
        seen[v]=pos
    print("pair",pair)
    for pos in pair or ():
        print("player pick",pos,a2.standard.game.phase)
        a2.standard._select_card(pos)
        for i in range(20):
            a1._update(1/60); a2._update(1/60); pump()
            if a2.standard.game.phase!="head": pass
        print("after pick: witch",a1.witch.phase,a1.witch.message,"std",a2.standard.phase,a2.standard.game.phase,"values",a1.witch.game.card_values())
