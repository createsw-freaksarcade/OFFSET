"""Logical coordinates rendered directly for capture-friendly SDL output."""
import pygame as native
import pygame.gfxdraw

# Rendering at desktop-native 4K caused every frame to move 33 MB through
# Python before Discord/OBS copied it again.  The game logical canvas is 720p;
# the SDL presenter performs the single final high-quality scale instead.
# 1280 × 720 logical layout rendered at the physical 1920 × 1080 default
# output. This is native 1080p, so it stays sharp without the 1440p upload
# cost on every frame.
SCALE = 1.5

def raw(surface):
    return surface.pixels if isinstance(surface, Surface) else surface

def ratio(surface):
    return surface.scale if isinstance(surface, Surface) else 1

def rect_scaled(rect, scale):
    return native.Rect(*(round(v * scale) for v in native.Rect(rect)))

class Surface:
    def __init__(self, size, flags=0, depth=0):
        self.scale = SCALE
        dimensions = tuple(round(v * SCALE) for v in size)
        self.pixels = native.Surface(dimensions, flags, depth) if depth else native.Surface(dimensions, flags)

    @classmethod
    def wrap(cls, pixels, scale=1):
        obj = cls.__new__(cls)
        obj.pixels, obj.scale = pixels, scale
        return obj

    def get_size(self): return tuple(round(v / self.scale) for v in self.pixels.get_size())
    def get_width(self): return self.get_size()[0]
    def get_height(self): return self.get_size()[1]
    def get_rect(self, **kwargs): return self._rect(kwargs)
    def _rect(self, kwargs):
        result = native.Rect((0, 0), self.get_size())
        for key, value in kwargs.items(): setattr(result, key, value)
        return result
    def fill(self, color, rect=None, special_flags=0):
        return self.pixels.fill(color, rect_scaled(rect, self.scale) if rect is not None else None, special_flags)
    def blit(self, source, dest, area=None, special_flags=0):
        pixels = raw(source)
        if ratio(source) != self.scale:
            pixels = native.transform.smoothscale(pixels, tuple(round(v / ratio(source) * self.scale) for v in pixels.get_size()))
        pos = (round(dest[0] * self.scale), round(dest[1] * self.scale))
        self.pixels.blit(pixels, pos, rect_scaled(area, self.scale) if area is not None else None, special_flags)
    def copy(self): return Surface.wrap(self.pixels.copy(), self.scale)
    def convert(self): return Surface.wrap(self.pixels.convert(), self.scale)
    def convert_alpha(self): return Surface.wrap(self.pixels.convert_alpha(), self.scale)
    def set_alpha(self, value): self.pixels.set_alpha(value)
    def get_alpha(self): return self.pixels.get_alpha()
    def set_clip(self, rect=None): self.pixels.set_clip(rect_scaled(rect, self.scale) if rect is not None else None)
    def get_clip(self): return native.Rect(*(round(v / self.scale) for v in self.pixels.get_clip()))
    def subsurface(self, rect): return Surface.wrap(self.pixels.subsurface(rect_scaled(rect, self.scale)), self.scale)

class Draw:
    def arc(self, surface, color, rect, start_angle, stop_angle, width=1):
        s = ratio(surface)
        return native.draw.arc(raw(surface), color, rect_scaled(rect, s), start_angle, stop_angle, max(1, round(width * s)))
    def rect(self, surface, color, rect, width=0, border_radius=0, **kwargs):
        s = ratio(surface)
        return native.draw.rect(raw(surface), color, rect_scaled(rect, s), round(width*s), border_radius=round(border_radius*s), **{k:round(v*s) for k,v in kwargs.items()})
    def line(self, surface, color, start, end, width=1):
        s=ratio(surface)
        return native.draw.line(raw(surface),color,tuple(v*s for v in start),tuple(v*s for v in end),max(1,round(width*s)))
    def circle(self, surface, color, center, radius, width=0):
        s=ratio(surface)
        return native.draw.circle(raw(surface),color,tuple(round(v*s) for v in center),round(radius*s),round(width*s))
    def polygon(self, surface, color, points, width=0):
        s=ratio(surface)
        return native.draw.polygon(raw(surface),color,[(round(x*s),round(y*s)) for x,y in points],round(width*s))

class Gfx:
    def __getattr__(self, name):
        def call(surface, points, color):
            s=ratio(surface)
            return getattr(native.gfxdraw,name)(raw(surface),[(round(x*s),round(y*s)) for x,y in points],color)
        return call

class Transform:
    def smoothscale(self, surface, size, dest_surface=None):
        size=tuple(max(1,round(v*SCALE)) for v in size)
        result=native.transform.smoothscale(raw(surface),size,raw(dest_surface)) if dest_surface is not None else native.transform.smoothscale(raw(surface),size)
        return dest_surface if dest_surface is not None else Surface.wrap(result,SCALE)
    scale = smoothscale
    def rotate(self, surface, angle): return Surface.wrap(native.transform.rotate(raw(surface),angle),ratio(surface))

class Image:
    def load(self, path): return Surface.wrap(native.image.load(path))
    def frombuffer(self, *args): return Surface.wrap(native.image.frombuffer(*args))
    def save(self, surface, path): return native.image.save(raw(surface),path)
    def tostring(self, surface, *args): return native.image.tostring(raw(surface),*args)

class API:
    Surface=Surface
    draw=Draw()
    gfxdraw=Gfx()
    transform=Transform()
    image=Image()
    def __getattr__(self, name): return getattr(native,name)

pygame=API()

def cover_image(source, size):
    """Center-crop before scaling, preserving the source aspect ratio."""
    pixels = raw(source)
    width, height = pixels.get_size()
    target_ratio = size[0] / size[1]
    if width / height > target_ratio:
        crop_width, crop_height = max(1, round(height * target_ratio)), height
    else:
        crop_width, crop_height = width, max(1, round(width / target_ratio))
    crop = pixels.subsurface(((width-crop_width)//2, (height-crop_height)//2, crop_width, crop_height))
    return Surface.wrap(native.transform.smoothscale(crop, tuple(round(v*SCALE) for v in size)), SCALE)
