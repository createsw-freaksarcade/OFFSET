"""OpenGL presentation for the existing logical 1280×720 game canvas."""

from __future__ import annotations

import struct

import moderngl
import pygame


class GPUCanvas:
    def __init__(self, width: int, height: int) -> None:
        self.ctx = moderngl.create_context()
        # Rotate upload textures so the CPU never waits for the GPU to finish
        # sampling the texture from the previous frame.
        self.textures = [self.ctx.texture((width, height), 4, dtype="f1") for _ in range(3)]
        for texture in self.textures:
            texture.swizzle = "BGR1"
            texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.texture_index = 0
        self.program = self.ctx.program(
            vertex_shader="""#version 330
                in vec2 in_position;
                in vec2 in_uv;
                out vec2 uv;
                void main() { gl_Position = vec4(in_position, 0.0, 1.0); uv = vec2(in_uv.x, 1.0-in_uv.y); }
            """,
            fragment_shader="""#version 330
                uniform sampler2D canvas;
                uniform float sharpness;
                in vec2 uv;
                out vec4 color;
                float cubic(float x) {
                    x = abs(x);
                    if (x < 1.0) return (1.5 * x - 2.5) * x * x + 1.0;
                    if (x < 2.0) return ((-0.5 * x + 2.5) * x - 4.0) * x + 2.0;
                    return 0.0;
                }
                void main() {
                    if (sharpness == 0.0) {
                        color = texture(canvas, uv);
                    } else {
                        vec2 tex_size = vec2(textureSize(canvas, 0));
                        vec2 pixel = uv * tex_size - 0.5;
                        ivec2 base = ivec2(floor(pixel));
                        vec2 f = fract(pixel);
                        vec3 sum = vec3(0.0);
                        for (int j = -1; j <= 2; ++j) {
                            for (int i = -1; i <= 2; ++i) {
                                ivec2 at = clamp(base + ivec2(i, j), ivec2(0), ivec2(tex_size) - 1);
                                sum += texelFetch(canvas, at, 0).rgb * cubic(float(i) - f.x) * cubic(float(j) - f.y);
                            }
                        }
                        color = vec4(clamp(sum, 0.0, 1.0), 1.0);
                    }
                }
            """,
        )
        vertices = struct.pack("16f", -1, -1, 0, 0, 1, -1, 1, 0, -1, 1, 0, 1, 1, 1, 1, 1)
        self.vertex_buffer = self.ctx.buffer(vertices)
        self.vao = self.ctx.vertex_array(self.program, [(self.vertex_buffer, "2f 2f", "in_position", "in_uv")])
        self.program["canvas"].value = 0
        self.program["sharpness"].value = 0.0
        self.width = width
        self.height = height

    def present(self, surface: pygame.Surface, window_size: tuple[int, int], fill_window: bool = False) -> None:
        window_width, window_height = window_size
        if fill_window:
            target_width, target_height = window_width, window_height
            offset_x = offset_y = 0
        else:
            scale = min(window_width / self.width, window_height / self.height)
            target_width, target_height = round(self.width * scale), round(self.height * scale)
            offset_x = (window_width - target_width) // 2
            offset_y = (window_height - target_height) // 2
        self.ctx.viewport = (0, 0, window_width, window_height)
        self.ctx.clear(0, 0, 0)
        # Upload the existing BGRA buffer without allocating and flipping 4K RGB bytes.
        texture = self.textures[self.texture_index]
        self.texture_index = (self.texture_index + 1) % len(self.textures)
        texture.write(surface.get_view("1"))
        texture.use(0)
        display_scale = max(target_width / self.width, target_height / self.height)
        self.program["sharpness"].value = 1.0 if 1.05 < display_scale <= 2.0 else 0.0
        self.ctx.viewport = (offset_x, offset_y, target_width, target_height)
        self.vao.render(moderngl.TRIANGLE_STRIP)
        pygame.display.flip()
