"""Reproduce the fate intro review sequence with the real scene and assets."""
import os
import sys
from pathlib import Path

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pygame
from game import fonts, presentation
from modes.tarot_race.pygame.scene import TarotRaceScene


def main():
    pygame.init()
    presentation.deactivate()
    pygame.display.set_mode((1440, 900))
    out = Path(__file__).resolve().parent
    scene = TarotRaceScene(n=12, seed=7)
    times = (0.0, 0.65, 1.2, 1.5, 1.775, 2.4)
    sheet = pygame.Surface((1440, 960))
    sheet.fill((12, 10, 16))
    for index, time in enumerate(times):
        scene.fate_timer = time
        frame = pygame.Surface((1440, 900))
        scene.draw(frame)
        pygame.image.save(frame, str(out / f'fate_{index}_{time:.3f}.png'))
        x, y = (index % 2) * 720, (index // 2) * 320
        sheet.blit(pygame.transform.smoothscale(frame, (480, 300)), (x + 120, y))
        label = fonts.get_font(16).render(f'{time:.3f} s', True, (241, 211, 155))
        sheet.blit(label, (x + 16, y + 300))
    pygame.image.save(sheet, str(out / 'fate_sequence.png'))
    for size in ((960, 600), (1920, 1080)):
        scene.fate_timer = 2.4
        frame = pygame.Surface(size)
        scene.draw(frame)
        pygame.image.save(frame, str(out / f'fate_final_{size[0]}.png'))
    try:
        from PIL import Image
    except ImportError:
        print('Pillow unavailable; PNG sequence captured.')
    else:
        frames = []
        for index in range(45):
            scene.fate_timer = index / 15
            frame = pygame.Surface((960, 600))
            scene.draw(frame)
            frames.append(Image.frombytes('RGB', frame.get_size(),
                                          pygame.image.tobytes(frame, 'RGB')))
        frames[0].save(out / 'fate_intro.gif', save_all=True,
                       append_images=frames[1:], duration=67, loop=0)
    pygame.quit()
    print(f'Fate value: {scene.game.fate_value}; captures: {out}')


if __name__ == '__main__':
    main()
