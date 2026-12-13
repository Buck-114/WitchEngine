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
def pump(n=10):
    for _ in range(n):
        host.poll(); guest.poll()
pump(20)
a1=app_module.App(screen=screen); a1.net=host; a1._attach_chat(); a1._show_room()
a2=app_module.App(screen=screen); a2.net=guest; a2._attach_chat(); a2._show_room()
host.invite(guest.my_mid); pump(5)
guest.accept_invite(guest.incoming_invites[0]["id"]); pump(5)
for _ in range(5): a1._update(1/60); a2._update(1/60); pump(1)
print("after accept", a1.scene,a2.scene, host.phase, guest.phase)
guest.submit_profile(P); pump(5)
a1._update(1/60); a2._update(1/60)
print("setup enabled",a1.setup.start_enabled, a1.setup.start_label)
a1._confirm_net_profile()
for _ in range(5): a1._update(1/60); a2._update(1/60); pump(1)
print("rps?",a1.scene,a2.scene,host.phase,guest.phase)
# choose
print("choices before",host.rps_commit,guest.rps_commit,host.rps_winner,guest.rps_winner)
a1.net.choose_rps("paper"); a2.net.choose_rps("scissors")
for i in range(5):
    a1.rps.update(1/60); a2.rps.update(1/60); pump(1)
print("winner",host.rps_winner,guest.rps_winner,"stages",a1.rps.stage,a2.rps.stage)
# advance timers
for step in range(20):
    for _ in range(30):
        a1.rps.update(1/60); a2.rps.update(1/60); pump(1)
    print(step, "stages",a1.rps.stage,a2.rps.stage,"fin",a1.rps.finished,a2.rps.finished,"scene",a1.scene,a2.scene,"phase",host.phase,guest.phase)
    if a1.rps.finished or a2.rps.finished:
        break
for _ in range(5):
    a1._update(1/60); a2._update(1/60); pump(1)
print("final scenes",a1.scene,a2.scene,"phases",host.phase,guest.phase)
if a1.scene in ("standard","witch"): print("a1 game",a1.standard.game if a1.scene=="standard" else a1.witch.game, "side",host.my_side())
if a2.scene in ("standard","witch"): print("a2 game",a2.standard.game if a2.scene=="standard" else a2.witch.game, "side",guest.my_side())
print("debug_hold",a1.debug_hold,a2.debug_hold)
