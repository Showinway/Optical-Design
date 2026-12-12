"""Forward ray geometry for rigid optical surfaces in the layout."""

import math

from .assembly import (ODL_SCALE, STAGES, _cube_face, _layout_spots,
                       mounting_height, odl_mirror_faces, stage_xy, stage_settings)
from .model import kind_of_type
from .mounts3d import MODELS


CUBES = {"pbs", "bs"}
SOURCES = {"laser", "laser_lbl_model", "white_light", "beam_entry"}
STRAIGHT = {"hwp", "qwp", "attenuator", "filter", "iris", "shutter"}


def _entry(origin, direction, point, normal):
    dot = sum(v * n for v, n in zip(direction, normal))
    if abs(dot) <= 1e-9:
        return None
    t = sum((p - o) * n for p, o, n in zip(point, origin, normal)) / dot
    return tuple(o + t * v for o, v in zip(origin, direction)) if t > 1e-8 else None


def _reflect(direction, normal):
    dot = sum(v * n for v, n in zip(direction, normal))
    return tuple(v - 2 * dot * n for v, n in zip(direction, normal))


def _axis(c):
    angle = math.radians(c.angle)
    return math.cos(angle), -math.sin(angle), 0.0


def _height(layout, c, beam_height):
    return mounting_height(layout, c, layout.table.style, beam_height)


def _world(spot, height):
    return spot[0], spot[1], spot[2] + height


def _local(spot, height):
    return spot[0], spot[1], spot[2] - height


def _odl_fold(c, entrance, direction):
    """Intersect both finite mirrors, reflecting at each, then exit the inlet plane."""
    scale = ODL_SCALE * c.display_scale
    faces = odl_mirror_faces(stage_settings(c)[0])
    axis = _axis(c)
    if sum(a * b for a, b in zip(axis, direction)) < 1 - 1e-6:
        return None
    segments = [(stage_xy(c, x * scale, y * scale),
                 stage_xy(c, xx * scale, yy * scale)) for (x, y), (xx, yy) in faces]
    points = [entrance]
    for _ in segments.copy():
        hits = []
        for left, right in segments:
            fx, fy = right[0] - left[0], right[1] - left[1]
            width = math.hypot(fx, fy)
            normal = -fy / width, fx / width, 0.0
            hit = _entry(points[-1], direction, (*left, entrance[2]), normal)
            if hit is None:
                continue
            u = ((hit[0] - left[0]) * fx + (hit[1] - left[1]) * fy) / width ** 2
            if -1e-7 <= u <= 1 + 1e-7:
                hits.append((math.dist(points[-1], hit), hit, normal, (left, right)))
        if not hits:
            return None
        _, hit, normal, face = min(hits, key=lambda item: item[0])
        segments.remove(face)
        points.append(hit)
        direction = _reflect(direction, normal)
    outgoing = _entry(points[-1], direction, entrance, axis)
    if outgoing is None:
        return None
    return (*points, outgoing), direction


def _receiver(c, point, height, origin, direction):
    kind = kind_of_type(c.type)
    x, y, z = point
    if c.type == "delay_odl600":
        axis = _axis(c)
        hit = _entry(origin, direction, point, axis)
        if hit is not None and abs(hit[2] - height) <= 0.75:
            fold = _odl_fold(c, hit, direction)
            if fold is not None:
                return hit, True, fold
    elif kind in CUBES:
        fx, fy = _cube_face(c)
        hit = _entry(origin, direction, (c.x, c.y, height), (-fy, fx, 0))
        half = (6.35 if c.type in ("pbs_half", "bs_half") else 12.7) * c.display_scale
        if hit is not None:
            ux, uy, _ = _axis(c)
            dx, dy = hit[0] - c.x, hit[1] - c.y
            inside = max(abs(dx * ux + dy * uy), abs(dx * uy - dy * ux), abs(hit[2] - height))
            if inside <= half + 1e-7:
                return hit, True, None
    elif kind == "mirror":
        hit = _entry(origin, direction, (c.x, c.y, height), _axis(c))
        model = MODELS.get(c.type)
        radius = ((model.mirror_disc or model.d_mirror or 25.4) if model else 25.4) * c.display_scale / 2
        if hit is not None and math.dist(hit, (c.x, c.y, height)) <= radius:
            return hit, True, None
    else:
        hit = _entry(origin, direction, point, direction)
        if hit is not None and (kind in STRAIGHT or math.dist(hit, point) <= 0.75 * c.display_scale):
            return hit, True, None
    if hit is None:
        t = max(0, sum((p - o) * v for p, o, v in zip(point, origin, direction)))
        hit = tuple(o + t * v for o, v in zip(origin, direction))
    return hit, False, None


def trace(layout, beam, beam_height=50.8, seen=frozenset()):
    """Return local endpoints, hit status, incoming direction and optional ODL fold."""
    source, receiver = layout.components.get(beam.source), layout.components.get(beam.target)
    if source is None or receiver is None or beam.id in seen:
        return None
    seen = seen | {beam.id}
    start, end = _layout_spots(layout, beam)
    zs, zr = (_height(layout, c, beam_height) for c in (source, receiver))
    origin, target = _world(start, zs), _world(end, zr)
    kind = kind_of_type(source.type)
    receiver_kind = kind_of_type(receiver.type)
    constrained = kind in CUBES | STRAIGHT | {"mirror"} or source.type == "delay_odl600"
    rays = []
    if constrained:
        for incoming in layout.beams.values():
            if (incoming.target != source.id or incoming.id in seen
                    or (beam.incident_beam_id and incoming.id != beam.incident_beam_id)
                    or (beam.wavelength_nm is not None and incoming.wavelength_nm is not None
                        and beam.wavelength_nm != incoming.wavelength_nm)):
                continue
            result = trace(layout, incoming, beam_height, seen)
            if result is None or not result[2]:
                continue
            _, hit, _, direction, fold = result
            world = _world(hit, zs)
            if source.type == "delay_odl600":
                if fold is not None:
                    points, outgoing = fold
                    rays.append((points[-1], outgoing))
            elif kind == "mirror":
                rays.append((world, _reflect(direction, _axis(source))))
            elif kind in CUBES:
                fx, fy = _cube_face(source)
                rays.extend(((world, direction), (world, _reflect(direction, (-fy, fx, 0)))))
            else:
                rays.append((world, direction))
    elif source.type in SOURCES and (receiver_kind in CUBES | {"mirror"} or receiver.type == "delay_odl600"):
        rays.append((origin, _axis(source)))
    else:
        d = tuple(p - o for p, o in zip(target, origin))
        length = math.hypot(*d)
        if length:
            rays.append((origin, tuple(v / length for v in d)))
    if not rays:
        return start, _local(origin, zr), False, (0.0, 0.0, 0.0), None

    candidates = []
    for origin, direction in rays:
        hit, valid, fold = _receiver(receiver, target, zr, origin, direction)
        # A connection identifies the intended receiving port. Among valid rays prefer the nearest spot.
        candidates.append((not valid, math.dist(hit, target), origin, hit, direction, fold))
    missed, _, origin, hit, direction, fold = min(candidates, key=lambda item: item[:2])
    return _local(origin, zs), _local(hit, zr), not missed, direction, fold


def odl_folds(layout, c, beam_height=50.8):
    for beam in layout.beams.values():
        if beam.target == c.id:
            result = trace(layout, beam, beam_height)
            if result is not None and result[4] is not None:
                yield result[4][0]
