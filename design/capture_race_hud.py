"""Capture the integrated race HUD at real game sizes."""
import os
import sys
from pathlib import Path
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import pygame
from game import presentation
from modes.tarot_race.pygame.scene import TarotRaceScene
pygame.init()
presentation.deactivate()
pygame.display.set_mode((1440,900))
out=ROOT/'design'/'race_hud_integrated'
out.mkdir(exist_ok=True)
scene=TarotRaceScene(n=12,seed=5)
scene.phase='idle'
scene.game.scores=[2,3]
scene.game.claimed=[[1,2],[3,4,5]]
for size in ((1440,900),(960,600),(1920,1080)):
    surface=pygame.Surface(size)
    scene.draw(surface)
    pygame.image.save(surface,out/f'race_{size[0]}x{size[1]}.png')
from game.scene_mode_setup import ModeSetupScene
setup = ModeSetupScene('tarot_race')
surface = pygame.Surface((1440, 900))
setup.draw(surface)
pygame.image.save(surface, out/'race_setup.png')
print(out)
pygame.quit()
