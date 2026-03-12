import struct
import pygame
import math
import random
import bleak
import asyncio
from abc import ABC, abstractmethod
from enum import Enum

# --- Constants ---
BLUETOOTH_ADDRESS = "A943078A-3315-8E45-7582-ACDC2DE319B3"
UUID_IMU_SERVICE = "1101"
UUID_ACCEL_X_CHAR = "2101"
UUID_ACCEL_Z_CHAR = "2103"
UUID_GYRO_Y_CHAR = "3102"

SUPER_COOLDOWN = 10000  # 10 seconds in ms
FREEZE_DURATION = 2000  # 2 seconds in ms


# --- Enums ---
class CollisionMessage(Enum):
    VERTICAL = 1
    HORIZONTAL = 2
    LOSE = 3
    WIN = 4
    NONE = 5


class GameState(Enum):
    MENU = 0
    PLAYING = 1
    LOSE = 2
    WIN = 3


class GameMode(Enum):
    SINGLE_PLAYER = 1
    TWO_PLAYER = 2


# --- Helper Functions ---
def choose_starting_vector(magnitude):
    angle = random.uniform(0, 2 * math.pi)
    x = math.cos(angle) * magnitude
    y = math.sin(angle) * magnitude
    return pygame.math.Vector2(x, y)


def detect_collision(obj1, obj2):
    if not isinstance(obj1, Sprite) or not isinstance(obj2, Sprite):
        return CollisionMessage.NONE
    x1, y1 = obj1.compute_extrema()
    x2, y2 = obj2.compute_extrema()
    if x1[1] >= x2[0] and x1[0] <= x2[1] and y1[1] >= y2[0] and y1[0] <= y2[1]:
        return obj2.collision_message
    else:
        return CollisionMessage.NONE


# --- Classes ---
class Sprite(ABC):
    def __init__(self, collision_message, dim, pos=pygame.Vector2(0, 0)):
        self.collision_message = collision_message
        self.dim = dim
        self.pos = pos

    @abstractmethod
    def render(self, surface):
        pass

    def move(self, dp=pygame.Vector2(0, 0)):
        self.pos += dp

    @abstractmethod
    def compute_extrema(self):
        pass


class Paddle(Sprite):
    def __init__(self, collision_message, pos, color="red"):
        super().__init__(collision_message, pygame.Vector2(30, 150), pos)
        self.color = color

    def render(self, surface):
        pygame.draw.rect(surface, self.color, pygame.Rect(self.pos, self.dim))

    def compute_extrema(self):
        return pygame.Vector2(self.pos[0], self.pos[0] + self.dim[0]), \
            pygame.Vector2(self.pos[1], self.pos[1] + self.dim[1])


class Ball(Sprite):
    def __init__(self, pos, velocity=pygame.Vector2(0, 0)):
        super().__init__(CollisionMessage.NONE, 15, pos)
        self.velocity = velocity

    def render(self, surface):
        pygame.draw.circle(surface, "black", self.pos, self.dim)

    def move(self, dp=None):
        if not dp:
            super().move(self.velocity)
        else:
            super().move(dp)

    def compute_extrema(self):
        return pygame.Vector2(self.pos[0] - self.dim, self.pos[0] + self.dim), \
            pygame.Vector2(self.pos[1] - self.dim, self.pos[1] + self.dim)


class Boundary(Sprite):
    def __init__(self, collision_message, dim, pos):
        super().__init__(collision_message, dim, pos)

    def render(self, surface):
        pass

    def compute_extrema(self):
        return pygame.Vector2(self.pos[0], self.pos[0] + self.dim[0]), \
            pygame.Vector2(self.pos[1], self.pos[1] + self.dim[1])


class StatusBar(Sprite):
    def __init__(self, pos, color="yellow"):
        super().__init__(CollisionMessage.NONE, pygame.Vector2(200, 20), pos)
        self.color = color
        self.progress = 0.0  # 0.0 to 1.0

    def render(self, surface):
        # Draw background (border)
        pygame.draw.rect(surface, "black", pygame.Rect(self.pos, self.dim), 2)
        # Draw inner fill
        fill_width = self.dim[0] * self.progress
        pygame.draw.rect(surface, self.color,
                         pygame.Rect(self.pos.x + 2, self.pos.y + 2, fill_width - 4, self.dim.y - 4))

    def compute_extrema(self):
        return pygame.Vector2(self.pos[0], self.pos[0] + self.dim[0]), \
            pygame.Vector2(self.pos[1], self.pos[1] + self.dim[1])


# --- Main Logic ---
async def main():
    move_down = True
    stop = False
    last_toggle_time = 0
    DEBOUNCE_THRESHOLD = 200

    # Super move signals
    p1_super_requested = False

    def notification_handler_z(sender, data):
        nonlocal move_down
        try:
            accel_z_value = struct.unpack('<f', data)[0]
            if accel_z_value > 3.0:
                move_down = False
            elif accel_z_value < -3.0:
                move_down = True
        except Exception:
            pass

    def notification_handler_x(sender, data):
        nonlocal stop, last_toggle_time
        try:
            accel_x_value = struct.unpack('<f', data)[0]
            current_time = pygame.time.get_ticks()
            if abs(accel_x_value) > 1.5 and (current_time - last_toggle_time > DEBOUNCE_THRESHOLD):
                stop = not stop
                last_toggle_time = current_time
        except Exception:
            pass

    def notification_handler_y(sender, data):
        nonlocal p1_super_requested
        try:
            gyro_y_value = struct.unpack('<f', data)[0]
            if abs(gyro_y_value) > 135:
                p1_super_requested = True
        except Exception:
            pass

    print(f"Connecting to {BLUETOOTH_ADDRESS}...")
    async with bleak.BleakClient(BLUETOOTH_ADDRESS) as client:
        print(f"Connected: {client.is_connected}")
        await client.start_notify(UUID_ACCEL_X_CHAR, notification_handler_x)
        await client.start_notify(UUID_ACCEL_Z_CHAR, notification_handler_z)
        await client.start_notify(UUID_GYRO_Y_CHAR, notification_handler_y)

        pygame.init()
        screen = pygame.display.set_mode((1280, 720))
        pygame.display.set_caption("IMU Pong")
        clock = pygame.time.Clock()

        running = True
        game_state = GameState.MENU
        current_mode = GameMode.SINGLE_PLAYER
        scores = [0, 0]
        dt = 0

        # Super move state variables
        p1_last_super_time = -SUPER_COOLDOWN
        p2_last_super_time = -SUPER_COOLDOWN
        p1_frozen_until = 0
        p2_frozen_until = 0

        # Initialize Game Sprites
        paddle1 = Paddle(CollisionMessage.HORIZONTAL, pygame.Vector2(20, 20), "red")
        paddle2 = Paddle(CollisionMessage.HORIZONTAL, pygame.Vector2(1230, 520), "blue")
        ball = Ball(pygame.Vector2(640, 360))

        # Status Bars
        p1_status = StatusBar(pygame.Vector2(20, 10), "red")
        p2_status = StatusBar(pygame.Vector2(1060, 10), "blue")

        top_wall = Boundary(CollisionMessage.VERTICAL, pygame.Vector2(1320, 20), pygame.Vector2(-20, -20))
        bottom_wall = Boundary(CollisionMessage.VERTICAL, pygame.Vector2(1320, 20), pygame.Vector2(-20, 720))
        left_wall = Boundary(CollisionMessage.LOSE, pygame.Vector2(20, 760), pygame.Vector2(-20, -20))
        right_wall = Boundary(CollisionMessage.WIN, pygame.Vector2(20, 760), pygame.Vector2(1280, -20))

        sprites = [paddle1, paddle2, ball, top_wall, left_wall, bottom_wall, right_wall, p1_status, p2_status]

        def reset_round():
            nonlocal p1_last_super_time, p2_last_super_time, p1_frozen_until, p2_frozen_until
            curr = pygame.time.get_ticks()
            p1_last_super_time = curr - SUPER_COOLDOWN
            p2_last_super_time = curr - SUPER_COOLDOWN
            p1_frozen_until = 0
            p2_frozen_until = 0
            ball.pos = pygame.Vector2(640, 360)
            ball.velocity = choose_starting_vector(200) * (60 / 1000)
            paddle1.pos = pygame.Vector2(20, 20)
            paddle2.pos = pygame.Vector2(1230, 520)

        def reset_game():
            nonlocal scores, p1_last_super_time, p2_last_super_time, p1_frozen_until, p2_frozen_until
            reset_round()
            scores = [0, 0]

        while running:
            current_time = pygame.time.get_ticks()
            p2_super_requested = False

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                if game_state == GameState.MENU and event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_1:
                        current_mode = GameMode.SINGLE_PLAYER
                        reset_game()
                        game_state = GameState.PLAYING
                    elif event.key == pygame.K_2:
                        current_mode = GameMode.TWO_PLAYER
                        reset_game()
                        game_state = GameState.PLAYING
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_r and game_state != GameState.PLAYING:
                        game_state = GameState.MENU
                    if event.key == pygame.K_SPACE and game_state == GameState.PLAYING and current_mode == GameMode.TWO_PLAYER:
                        p2_super_requested = True

            if game_state == GameState.MENU:
                screen.fill("black")
                font = pygame.font.SysFont("Arial", 50)
                screen.blit(font.render("IMU PONG", True, "white"), (540, 200))
                screen.blit(font.render("1: Single Player | 2: Two Player", True, "gray"), (380, 350))

            elif game_state == GameState.PLAYING:
                screen.fill("light gray")
                keys = pygame.key.get_pressed()

                # Process Super Move Requests
                if p1_super_requested and (current_time - p1_last_super_time >= SUPER_COOLDOWN):
                    p2_frozen_until = current_time + FREEZE_DURATION
                    p1_last_super_time = current_time
                p1_super_requested = False  # Reset flag

                if p2_super_requested and (current_time - p2_last_super_time >= SUPER_COOLDOWN):
                    p1_frozen_until = current_time + FREEZE_DURATION
                    p2_last_super_time = current_time

                # Update Status Bars
                p1_status.progress = min(1.0, (current_time - p1_last_super_time) / SUPER_COOLDOWN)
                p2_status.progress = min(1.0, (current_time - p2_last_super_time) / SUPER_COOLDOWN)

                # Paddle 1 Logic
                ds1 = pygame.Vector2(0, 0)
                if current_time > p1_frozen_until:
                    if not stop: ds1.y += 300 * dt if move_down else -300 * dt
                paddle1.move(ds1)

                # Paddle 2 Logic
                ds2 = pygame.Vector2(0, 0)
                if current_time > p2_frozen_until:
                    if current_mode == GameMode.SINGLE_PLAYER:
                        max_move = 150 * dt
                        ds2.y += max_move if paddle2.pos.y < ball.pos.y else -max_move
                    else:
                        if keys[pygame.K_UP]: ds2.y -= 300 * dt
                        if keys[pygame.K_DOWN]: ds2.y += 300 * dt
                paddle2.move(ds2)

                ball.move()

                # Render & Collisions
                for sprite in sprites:
                    if sprite == p2_status and current_mode == GameMode.SINGLE_PLAYER: continue
                    sprite.render(screen)
                    msg = detect_collision(ball, sprite)
                    if msg == CollisionMessage.VERTICAL:
                        ball.velocity.y *= -1
                    elif msg == CollisionMessage.HORIZONTAL:
                        ball.velocity.x *= -1
                    elif msg in [CollisionMessage.LOSE, CollisionMessage.WIN]:
                        scores[0 if msg == CollisionMessage.WIN else 1] += 1
                        reset_round()

                # Scoreboard
                font = pygame.font.SysFont("Arial", 40)
                text = font.render(f"{scores[0]}-{scores[1]}", True, "black")
                screen.blit(text, text.get_rect(center=(640, 50)))

                if scores[0] == 7:
                    game_state = GameState.WIN
                elif scores[1] == 7:
                    game_state = GameState.LOSE

            elif game_state in [GameState.WIN, GameState.LOSE]:
                screen.fill("green" if game_state == GameState.WIN else "red")
                font = pygame.font.SysFont("Arial", 50)
                screen.blit(font.render("You Win!" if game_state == GameState.WIN else "You Lose!", True, "black"),
                            (540, 360))

            dt = clock.tick(60) / 1000
            pygame.display.flip()
            await asyncio.sleep(0)

        pygame.quit()


if __name__ == "__main__":
    asyncio.run(main())